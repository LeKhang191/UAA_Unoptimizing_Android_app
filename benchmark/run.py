#!/usr/bin/env python3
"""Compact UAA/OAA benchmark; five report files only. Python 3 + ADB."""
import argparse
import csv
import datetime as dt
import math
import os
import re
import statistics as stats
import subprocess
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

APPS = {'UAA': 'com.example.productimageapp', 'OAA': 'com.example.productimageappoptimizever'}


# 1. ADB: dieu khien Android va mang trong emulator

def adb(*args, timeout=60):
    result = subprocess.run(['adb', *map(str, args)], capture_output=True, timeout=timeout)
    if result.returncode:
        stderr = result.stderr.decode(errors='replace')
        stdout = result.stdout.decode(errors='replace')
        raise RuntimeError(f'adb {args}: {stderr} {stdout}')
    return result.stdout.decode(errors='replace')


def shell(*args):
    return adb('shell', *args)


def supports_offline_test(serial):
    """ADB local/USB van ket noi khi tat mang trong Android."""
    return bool(serial) and ':' not in serial and '._adb-tls-' not in serial


def default_network():
    """Doc default network de xac minh trang thai online/offline cua Android."""
    output = shell('dumpsys', 'connectivity')
    match = re.search(r'^[ \t]*Active default network:[ \t]*(.*?)[ \t]*\r?$', output, re.M | re.I)
    if not match:
        raise RuntimeError('Cannot verify default network from dumpsys connectivity')
    name = match.group(1).strip().lower()
    if name in ('none', 'null', 'no network', '-1'):
        return False
    if name.isdigit() or name.startswith('network{') or name.startswith('networkagentinfo'):
        return True
    raise RuntimeError(f'Unrecognized active default network: {name}')


def wait_network(online, timeout=30):
    deadline = time.monotonic() + timeout
    while True:
        if default_network() == online:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError(f'Network did not become {"online" if online else "offline"}')
        time.sleep(1)


def radio_state(key):
    state = shell('settings', 'get', 'global', key).strip()
    if state not in ('0','1'):
        raise RuntimeError(f'Cannot safely restore {key}: {state!r}; use --manual-network')
    return state == '1'


@contextmanager
def offline_network(manual=False):
    """Chi tat mang trong Android; finally khoi phuc trang thai ban dau."""
    if manual:
        try:
            input('Turn guest Wi-Fi AND mobile data OFF, then Enter. ')
            wait_network(False)
            yield
        finally:
            input('Restore guest Internet, then Enter. ')
            wait_network(True)
        return
    wifi = radio_state('wifi_on')
    data = radio_state('mobile_data')
    wait_network(True)
    try:
        print('TC05: disabling guest Wi-Fi and mobile data', flush=True)
        shell('svc','wifi','disable')
        shell('svc','data','disable')
        wait_network(False)
        yield
    finally:
        print('TC05: restoring guest network', flush=True)
        errors = []
        for radio, enabled in [('wifi',wifi),('data',data)]:
            try:
                shell('svc',radio,'enable' if enabled else 'disable')
            except Exception as exc:
                errors.append(str(exc))
        if errors:
            raise RuntimeError('Network restore failed: ' + '; '.join(errors))
        wait_network(True)


# 2. Phan tich log va so do Android

def parse_metrics(log, run):
    rows = []
    for line in log.splitlines():
        if 'IMGM|' not in line:
            continue
        fields = line.split('IMGM|', 1)[1].split('|')
        row = dict(part.split('=', 1) for part in fields if '=' in part)
        if row.get('run') == run:
            rows.append(row)
    return rows


def number(text, pattern):
    match = re.search(pattern, text, re.M)
    return float(match.group(1)) if match else None


def parse_top_cpu(text, pid):
    """Lay mau cuoi tu top, ho tro header toybox bi ghep cot."""
    columns = None
    snapshots = []
    for line in text.splitlines():
        fields = line.replace('S[%CPU]', 'S %CPU').split()
        if 'PID' in fields and '%CPU' in fields:
            columns = (fields.index('PID'), fields.index('%CPU'))
            snapshots.append(None)
        elif columns and snapshots and len(fields) > max(columns):
            pid_col, cpu_col = columns
            if fields[pid_col] == str(pid):
                try:
                    snapshots[-1] = float(fields[cpu_col].rstrip('%'))
                except ValueError:
                    pass
    return snapshots[-1] if len(snapshots) >= 2 else None


def median_field(rows, key):
    values = [float(row[key]) for row in rows
              if row.get(key) not in (None, '', '-1') and float(row[key]) >= 0]
    return stats.median(values) if values else None


def summarize_requests(rows):
    # Chi do workload list; detail co the khac kich thuoc va muc dich.
    list_requests = [row for row in rows if row.get('scope') == 'list']
    successful = [row for row in list_requests if row.get('ok') == '1']
    latencies = [int(row['ms']) for row in successful]
    memory_hits = sum(row.get('src') == 'MEMORY_CACHE' for row in successful)
    disk_hits = sum(row.get('src') == 'DISK' for row in successful)
    return dict(
        requests_ok=len(successful),
        requests_error=sum(row.get('ok') == '0' for row in list_requests),
        requests_cancel=sum(row.get('ok') == 'cancel' for row in list_requests),
        unique_ok=len({row['id'] for row in successful}),
        first_ready_ms=min((int(row['t']) for row in successful), default=None),
        median_ready_ms=stats.median(latencies) if latencies else None,
        median_decode_ms=median_field(successful, 'decode_ms'),
        median_http_bytes=median_field(successful, 'http_bytes'),
        median_bitmap_kb=median_field(successful, 'kb'),
        memory_hits=memory_hits,
        disk_hits=disk_hits,
        cache_hit_pct=100 * (memory_hits + disk_hits) / len(successful) if successful else None,
    )


def summarize_device(samples, gfx):
    pss = [row['pss_kb'] for row in samples if row['pss_kb'] is not None]
    cpu = [row['cpu_pct'] for row in samples if row['cpu_pct'] is not None]
    # Peak PSS/CPU chi la max cua mau da lay; thieu mau thi de trong.
    return dict(
        sampled_peak_pss_kb=max(pss) if pss else None,
        sampled_cpu_peak_pct=max(cpu) if cpu else None,
        cpu_sample_count=len(cpu),
        frames=number(gfx, r'Total frames rendered:\s*(\d+)'),
        janky_frames=number(gfx, r'Janky frames:\s*(\d+)'),
        jank_pct=number(gfx, r'Janky frames:\s*\d+\s*\(([\d.]+)%\)'),
        sample_count=len(pss),
    )


# 3. Lay mau tai nguyen va chay test case

def sample_device(pkg, pid, interval, stop, samples, failures):
    """Thread phu lay RAM/CPU cho den khi phase phat tin hieu dung."""
    sample_index = 0
    while not stop.is_set():
        try:
            mem = shell('dumpsys', 'meminfo', pkg)
            pss = number(mem, r'TOTAL PSS:\s*(\d+)')
            if pss is None:
                pss = number(mem, r'^\s*TOTAL\s+(\d+)\s')
            cpu_pct = None
            try:
                if pid.isdigit():
                    cpu_pct = parse_top_cpu(shell('top', '-b', '-n', '2', '-d', '1', '-p', pid), pid)
                if cpu_pct is None:
                    failures.append(f'CPU sample {sample_index}: unavailable')
            except (RuntimeError, subprocess.TimeoutExpired) as e:
                failures.append(f'CPU sample {sample_index}: {e}')
            samples.append({'pss_kb': pss, 'cpu_pct': cpu_pct})
            sample_index += 1
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            failures.append(str(e))
            break
        stop.wait(interval)


def review_status(row):
    """Danh dau PID khong nhat quan hoac thieu bang chung do luong."""
    has_requests = any(row[key] for key in (
        'requests_ok', 'requests_error', 'requests_cancel',
    ))
    warm = row['phase'] in ('memory-warm', 'offline-warm', 'offline-uncached')
    pid = row['pid']
    if (
        not pid.isdigit()
        or row['final_pid'] != pid
        or not row['marker_found']
        or not has_requests
        or (warm and row['previous_pid'] != pid)
    ):
        return 'CHECK_PROCESS_OR_LOG'
    return 'MANUAL_REVIEW_REQUIRED'


class Runner:
    def __init__(self, args):
        self.args = args
        timestamp = dt.datetime.now().strftime('%Y%m%d-%H%M%S')
        run_suffix = uuid.uuid4().hex[:6]
        self.out = Path(args.out).expanduser().resolve() / f'{timestamp}-{run_suffix}'
        self.out.mkdir(parents=True)
        self.rows = []
        size = shell('wm', 'size')
        match = re.findall(r'(\d+)x(\d+)', size)
        if not match:
            raise RuntimeError('Cannot identify screen size')
        self.w, self.h = map(int, match[-1])
        self.device = shell('getprop', 'ro.product.model').strip()
        self.android = shell('getprop', 'ro.build.version.release').strip()
        self.screen = f'{self.w}x{self.h}'
        self.density = shell('wm', 'density').strip().splitlines()[-1]
        print('Output:', self.out, flush=True)

    def cold(self, pkg):
        shell('am', 'force-stop', pkg)
        result = shell('pm', 'clear', pkg)
        if 'Success' not in result:
            raise RuntimeError('pm clear failed: ' + result)

    def scroll_list(self):
        """Dung cung workload cuon cho ca UAA va OAA."""
        time.sleep(2)
        for _ in range(self.args.swipes):
            x, y1, y2 = self.w // 2, int(self.h * .78), int(self.h * .25)
            shell('input', 'swipe', x, y1, x, y2, 150)
            time.sleep(.15)

    def phase(
        self, app, tc, phase, rep, *, count=100, mode='NORMAL',
        offset=0, cold=False, restart=False, scroll=False,
    ):
        """Chuan bi, mo app, do, kiem tra va luu tung phase."""
        pkg = APPS[app]
        # Cold xoa data/cache app; restart chi dung process de thu Disk Cache.
        if cold:
            self.cold(pkg)
        elif restart:
            shell('am', 'force-stop', pkg)
        run = uuid.uuid4().hex
        print(f'{rep:02d}-{app}-{tc}-{phase}', flush=True)
        shell('dumpsys', 'gfxinfo', pkg, 'reset')
        # PID truoc/sau launch giup xac minh phase warm giu nguyen process.
        previous_pid = shell('pidof', pkg, '||', 'true').strip()
        launch = shell(
            'am', 'start', '-W', '-f', '0x20000000', '-n', pkg + '/.MainActivity',
            '--ei', 'count', count, '--ei', 'seedOffset', offset,
            '--es', 'TEST_MODE', mode, '--es', 'runId', run,
        )
        if 'Error:' in launch or 'Exception' in launch:
            raise RuntimeError(launch)
        pid = shell('pidof', pkg, '||', 'true').strip()
        samples, failures = [], []
        stop = threading.Event()
        thread = threading.Thread(
            target=sample_device,
            args=(pkg, pid, self.args.sample_interval, stop, samples, failures),
            daemon=True,
        )
        thread.start()
        try:
            if scroll:
                self.scroll_list()
            time.sleep(self.args.wait)
        finally:
            stop.set()
            thread.join()
        gfx = shell('dumpsys', 'gfxinfo', pkg)
        log = adb('logcat', '-d', '-v', 'threadtime', '-s', 'ImgMetric:I', 'AndroidRuntime:E', '*:S')
        rows = parse_metrics(log, run)
        marker_pattern = rf'BENCH\|run={re.escape(run)}\|event=start\|count={count}\|mode={re.escape(mode)}\|'
        row = dict(
            app=app, tc=tc, phase=phase, repeat=rep, count=count, mode=mode, run=run,
            pid=pid, previous_pid=previous_pid,
            final_pid=shell('pidof', pkg, '||', 'true').strip(),
            marker_found=bool(re.search(marker_pattern, log)),
        )
        row.update(summarize_requests(rows))
        row.update(summarize_device(samples, gfx))
        row['review'] = review_status(row)
        row.update(device=self.device, android=self.android, screen=self.screen,
                   density=self.density, wait_s=self.args.wait, swipes=self.args.swipes,
                   sample_interval_s=self.args.sample_interval,
                   sample_errors=len(failures), seed_offset=offset)
        self.rows.append(row)
        save_summary(self.rows, self.out)
        print(f'Completed {len(self.rows)} phases | {row["review"]}', flush=True)

    def execute(self, app, tc, rep):
        """Chay cac phase cua mot test case theo dung thu tu."""
        phase = self.phase
        if tc == 'TC01':
            phase(app, tc, 'cold', rep, cold=True)
        elif tc == 'TC02':
            phase(app, tc, 'cold-prime', rep, cold=True)
            phase(app, tc, 'memory-warm', rep)
            phase(app, tc, 'disk-restart', rep, restart=True)
        elif tc == 'TC03':
            phase(app, tc, 'fast-scroll', rep, cold=True, scroll=True)
        elif tc == 'TC04':
            phase(app, tc, 'high-res', rep, cold=True, mode='HIGH_RES', scroll=True)
        elif tc == 'TC05':
            wait_network(True)
            phase(app, tc, 'online-prime', rep, cold=True)
            if not self.rows[-1]['requests_ok'] or self.rows[-1]['review'] != 'MANUAL_REVIEW_REQUIRED':
                raise RuntimeError('TC05 prime failed: no successful request. Check Internet.')
            with offline_network(self.args.manual_network):
                for name, options in (
                    ('offline-warm', {}),
                    ('offline-disk', {'restart': True}),
                    ('offline-uncached', {'offset': 10000}),
                ):
                    if default_network():
                        raise RuntimeError('TC05 guest network returned before offline phase')
                    phase(app, tc, name, rep, **options)
                    if default_network():
                        self.rows[-1]['review'] = 'CHECK_NETWORK'
                        save_summary(self.rows, self.out)
                        raise RuntimeError('TC05 guest network returned during offline phase')
        elif tc == 'TC06':
            phase(app, tc, 'broken-url', rep, cold=True, mode='BROKEN_URL')
        elif tc == 'TC07':
            for count in (100, 500, 1000):
                phase(app, tc, f'count-{count}', rep, cold=True, count=count, scroll=True)
        shell('am', 'force-stop', APPS[app])


# 4. Ke hoach test va cau truc CSV

# Ten, don vi, he so doi don vi va huong cai thien; none = chi mo ta.
METRICS = {
    'first_ready_ms': ('First Image Ready', 'ms', 1, 'lower'),
    'median_ready_ms': ('Median Image Ready', 'ms', 1, 'lower'),
    'median_decode_ms': ('Decode Time', 'ms', 1, 'lower'),
    'median_http_bytes': ('HTTP Data', 'KiB', 1024, 'lower'),
    'median_bitmap_kb': ('Bitmap Memory', 'MiB', 1024, 'lower'),
    'sampled_peak_pss_kb': ('Peak RAM (PSS)', 'MiB', 1024, 'lower'),
    'sampled_cpu_peak_pct': ('Peak CPU', '%', 1, 'lower'),
    'jank_pct': ('Jank Rate', '%', 1, 'lower'),
    'frames': ('Total Frames', 'frames', 1, 'none'),
    'cache_hit_pct': ('Cache Hit Rate', '%', 1, 'pp'),
    'requests_ok': ('Successful Requests', 'requests', 1, 'none'),
    'requests_error': ('Failed Requests', 'requests', 1, 'none'),
    'memory_hits': ('Memory Cache Hits', 'requests', 1, 'none'),
    'disk_hits': ('Disk Cache Hits', 'requests', 1, 'none'),
}
SELECT = {
    'TC01': ('first_ready_ms','median_ready_ms','median_decode_ms','median_http_bytes','median_bitmap_kb','sampled_peak_pss_kb'),
    'TC02': ('first_ready_ms','cache_hit_pct','memory_hits','disk_hits'),
    'TC03': ('median_ready_ms','requests_ok','sampled_peak_pss_kb','sampled_cpu_peak_pct','jank_pct','frames'),
    'TC04': ('first_ready_ms','median_decode_ms','median_http_bytes','median_bitmap_kb','sampled_peak_pss_kb'),
    'TC05': ('requests_ok','requests_error','memory_hits','disk_hits'),
    'TC06': ('requests_ok','requests_error'),
    'TC07': ('first_ready_ms','median_ready_ms','requests_ok','sampled_peak_pss_kb','sampled_cpu_peak_pct','jank_pct','frames'),
}
PHASES = {
    'TC01': ['cold'],
    'TC02': ['cold-prime','memory-warm','disk-restart'],
    'TC03': ['fast-scroll'],
    'TC04': ['high-res'],
    'TC05': ['online-prime','offline-warm','offline-disk','offline-uncached'],
    'TC06': ['broken-url'],
    'TC07': ['count-100','count-500','count-1000'],
}
SUMMARY_ID = {'app':'App','tc':'Test Case','phase':'Phase','repeat':'Repeat',
              'count':'Image Count','mode':'Mode'}
SUMMARY_AUDIT = {
    'requests_cancel':'Cancelled Requests','unique_ok':'Unique Successful Images',
    'janky_frames':'Janky Frames','sample_count':'RAM Sample Count',
    'cpu_sample_count':'CPU Sample Count','review':'Review',
    'run':'Run ID','pid':'PID','previous_pid':'Previous PID','final_pid':'Final PID',
    'marker_found':'Marker Found','sample_errors':'Sample Errors',
    'device':'Device','android':'Android','screen':'Screen','density':'Density',
    'wait_s':'Wait (s)','swipes':'Swipes','sample_interval_s':'Sample Interval (s)',
    'seed_offset':'Seed Offset'}
SUMMARY_METRICS = {key:f'{label} ({unit})' for key,(label,unit,_,_) in METRICS.items()}
SUMMARY_FIELDS = list(SUMMARY_ID.values())+list(SUMMARY_METRICS.values())+list(SUMMARY_AUDIT.values())


# 5. Tong hop bao cao va so sanh theo cap

def value(row, key):
    try:
        v = float(row.get(key))
        return v if math.isfinite(v) and v >= 0 else None
    except (ValueError, TypeError):
        return None

def atomic_csv(path, fields, rows):
    # Ghi file tam roi thay the atomic, tranh de lai CSV ghi do.
    tmp = path.with_suffix(path.suffix + '.tmp')
    try:
        with tmp.open('w', newline='', encoding='utf-8-sig') as file:
            writer = csv.DictWriter(file, fieldnames=fields, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()

def save_summary(rows, out):
    formatted = []
    for r in sorted(rows,key=lambda r:(0 if r['app']=='UAA' else 1,int(r['repeat']),r['tc'],PHASES[r['tc']].index(r['phase']))):
        item = {label:r.get(key) for key,label in {**SUMMARY_ID,**SUMMARY_AUDIT}.items()}
        for key,label in SUMMARY_METRICS.items():
            n = value(r,key)
            # Giu do chinh xac de tong hop lai; CSV so sanh moi lam tron 2 so.
            item[label] = n/METRICS[key][2] if n is not None else None
        formatted.append(item)
    atomic_csv(out/'summary.csv', SUMMARY_FIELDS, formatted)


def phase_key(r):
    return r['tc'], r['phase'], int(r['count']), r['mode']

def grouped_rows(rows):
    grouped = {}
    seen = set()
    for r in rows:
        key = (*phase_key(r), r['app'], int(r['repeat']))
        if key in seen:
            raise ValueError(f'Duplicate measurement: {key}')
        seen.add(key)
        if r.get('review') != 'MANUAL_REVIEW_REQUIRED':
            continue
        grouped.setdefault(phase_key(r), {}).setdefault(r['app'], {})[int(r['repeat'])] = r
    return grouped

def paired(group, key):
    """So sanh cac repeat ghep cap co cung dieu kien test."""
    uaa = group.get('UAA', {})
    oaa = group.get('OAA', {})
    context = (
        'device', 'android', 'screen', 'density', 'wait_s',
        'swipes', 'sample_interval_s', 'seed_offset',
    )
    pairs = []
    for repeat in sorted(uaa.keys() & oaa.keys()):
        uaa_row, oaa_row = uaa[repeat], oaa[repeat]
        if any(uaa_row.get(k) != oaa_row.get(k) for k in context):
            continue
        uaa_value = value(uaa_row, key)
        oaa_value = value(oaa_row, key)
        if uaa_value is not None and oaa_value is not None:
            pairs.append((uaa_value, oaa_value))
    if not pairs:
        return None, None, 0
    return (
        stats.median(uaa_value for uaa_value, _ in pairs),
        stats.median(oaa_value for _, oaa_value in pairs),
        len(pairs),
    )


COMPARISON_FIELDS = [
    'Test Case', 'Phase', 'Image Count', 'Mode', 'Metric', 'Unit',
    'Paired Runs', 'UAA', 'OAA', 'Improvement (%)', 'Difference (pp)', 'Note',
]


def comparison_note(tc, phase, key, count):
    if not count:
        return 'No comparable samples'
    if tc == 'TC05' and phase != 'online-prime':
        return 'Offline; check expected cache behaviour'
    if tc == 'TC06':
        return 'Expected failures; check both apps'
    if key == 'jank_pct':
        return 'Check frame counts in summary'
    return 'Manual review'


def compare(rows, out):
    """Ghi CSV TC08 doi chieu UAA/OAA va ba bieu do SVG."""
    grouped = grouped_rows(rows)
    all_keys = sorted(
        {phase_key(r) for r in rows},
        key=lambda x: (x[0], PHASES[x[0]].index(x[1]), x[2], x[3]),
    )
    comparisons = []
    for tc, phase, count, mode in all_keys:
        group = grouped.get((tc, phase, count, mode), {})
        for key in SELECT[tc]:
            label, unit, divisor, direction = METRICS[key]
            uaa, oaa, paired_count = paired(group, key)
            improvement = None
            difference_pp = None
            # Chi so cang thap cang tot: (UAA - OAA) / UAA; cache dung diem %.
            if direction == 'lower' and uaa is not None and uaa > 0:
                improvement = round(100 * (uaa - oaa) / uaa, 2)
            if direction == 'pp' and uaa is not None:
                difference_pp = round(oaa - uaa, 2)

            comparisons.append({
                'Test Case': tc,
                'Phase': phase,
                'Image Count': count,
                'Mode': mode,
                'Metric': label,
                'Unit': unit,
                'Paired Runs': paired_count,
                'UAA': round(uaa / divisor, 2) if uaa is not None else None,
                'OAA': round(oaa / divisor, 2) if oaa is not None else None,
                'Improvement (%)': improvement,
                'Difference (pp)': difference_pp,
                'Note': comparison_note(tc, phase, key, paired_count),
            })
    atomic_csv(out / 'TC08-comparison.csv', COMPARISON_FIELDS, comparisons)
    for key in ('first_ready_ms', 'sampled_peak_pss_kb', 'jank_pct'):
        chart(key, grouped, all_keys, out)


def chart(key, grouped, all_keys, out):
    from html import escape
    label, unit, divisor, _ = METRICS[key]
    data = []
    for tc, phase, count, mode in all_keys:
        a,b,n = paired(grouped.get((tc,phase,count,mode),{}), key)
        if n:
            data.append((f'{tc} {phase} (n={n})',a/divisor,b/divisor))
    maxval = max([1]+[max(a,b) for _,a,b in data])
    h = max(130,100+64*len(data))
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{h}" viewBox="0 0 1000 {h}">',
           '<rect width="100%" height="100%" fill="white"/>',
           f'<text x="20" y="30" font-family="sans-serif" font-size="21">{escape(label)} ({escape(unit)})</text>',
           '<text x="20" y="55" font-family="sans-serif" font-size="14">UAA (gray) / OAA (blue) - medians of paired runs; manual review required</text>']
    if not data:
        svg.append('<text x="20" y="100" font-family="sans-serif" font-size="16">No comparable samples.</text>')
    for i,(name,a,b) in enumerate(data):
        y=76+i*64
        svg.append(f'<text x="20" y="{y+16}" font-family="sans-serif" font-size="14">{escape(name)}</text>')
        for j,(v,color) in enumerate(((a,'#64748b'),(b,'#2563eb'))):
            w=v/maxval*500
            yy=y+j*23
            svg.append(f'<rect x="310" y="{yy}" width="{w:.2f}" height="17" fill="{color}"/><text x="{320+w:.2f}" y="{yy+13}" font-family="sans-serif" font-size="13">{v:.2f}</text>')
    svg.append('</svg>')
    (out/f'TC08-{key}.svg').write_text(''.join(svg), encoding='utf-8')

def read_summary(path, repeat):
    with path.open(newline='',encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    required = {'tc','phase','count','mode','repeat','app','review','sampled_cpu_peak_pct'}
    if rows and set(SUMMARY_ID.values()).issubset(rows[0]) and set(SUMMARY_METRICS.values()).issubset(rows[0]):
        converted = []
        for r in rows:
            item = {k:r.get(label) for k,label in {**SUMMARY_ID,**SUMMARY_AUDIT}.items()}
            if item.get('sample_count') is None:
                item['sample_count'] = r.get('RAM Sample Count (attempted)')
            for k,label in SUMMARY_METRICS.items():
                n = value(r,label)
                item[k] = n*METRICS[k][2] if n is not None else None
            converted.append(item)
        rows = converted
    if not rows or not required.issubset(rows[0]):
        raise ValueError('Expected original CPU-v4 or Lite summary.csv')
    return [r for r in rows if 1 <= int(r['repeat']) <= repeat]


# 6. Tham so CLI va thu tu chay benchmark

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', choices=['UAA','OAA','both'], default='both')
    parser.add_argument('--tc', nargs='+', choices=[f'TC{i:02}' for i in range(1,9)], default=list(PHASES)+['TC08'])
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--wait', type=float, default=15)
    parser.add_argument('--swipes', type=int, default=8)
    parser.add_argument('--sample-interval', type=float, default=2)
    parser.add_argument('--out', default='benchmark-lite')
    parser.add_argument('--confirm-clear-data', action='store_true')
    parser.add_argument('--manual-network', action='store_true', help='Use manual guest network toggles in TC05')
    parser.add_argument('--from-summary', type=Path, help='Reformat original CPU v4 or Lite summary.csv without ADB')
    args = parser.parse_args()
    if (not math.isfinite(args.wait) or not math.isfinite(args.sample_interval)
            or min(args.repeat,args.wait,args.swipes,args.sample_interval) < 1):
        parser.error('Numeric arguments must be positive')
    if args.from_summary:
        rows = read_summary(args.from_summary, args.repeat)
        if not rows:
            parser.error('No rows in selected repeats')
        grouped_rows(rows)
        out = Path(args.out).expanduser().resolve()
        out.mkdir(parents=True, exist_ok=False)
        save_summary(rows,out)
        compare(rows,out)
        print(f'Reformatted {len(rows)} phases into {out}')
        return
    if not args.confirm_clear_data:
        parser.error('This benchmark clears selected test app data. Pass --confirm-clear-data')
    tcs = sorted(set(args.tc)-{'TC08'})
    if not tcs:
        parser.error('TC08 needs a measured scenario; or use --from-summary')
    if 'TC05' in tcs:
        serial = adb('get-serialno').strip()
        if not supports_offline_test(serial):
            parser.error('TC05 requires local Emulator or USB ADB')
        if not args.manual_network and not serial.startswith('emulator-'):
            parser.error('Automatic network toggling is restricted to local Emulator; use --manual-network for USB')
        if not args.manual_network:
            radio_state('wifi_on')
            radio_state('mobile_data')
        wait_network(True)
    apps = list(APPS) if args.app=='both' else [args.app]
    for app in apps:
        if not shell('pm','path',APPS[app]).startswith('package:'):
            parser.error(f'{app} is not installed')
    runner = Runner(args)
    expected = args.repeat * len(apps) * sum(len(PHASES[tc]) for tc in tcs)
    print(f'Target: {expected} phases, {args.repeat} repeats. TC05 network mode: {"manual" if args.manual_network else "automatic"}.')
    try:
        for rep in range(1,args.repeat+1):
            for tc in tcs:
                # Doi thu tu UAA/OAA moi repeat de giam sai lech do thu tu chay.
                for app in (apps if rep%2 else apps[::-1]):
                    runner.execute(app,tc,rep)
    finally:
        save_summary(runner.rows,runner.out)
        compare(runner.rows,runner.out)
        print(f'Completed {len(runner.rows)}/{expected} phases')
        print('Reports (verify Paired Runs and Review):',runner.out)

if __name__ == '__main__':
    main()
