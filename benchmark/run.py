#!/usr/bin/env python3
"""ADB benchmark for the two apps. Requires Python 3 and a connected Android device."""
import argparse
import csv
import datetime as dt
import json
import re
import statistics as stats
import subprocess
import threading
import time
import uuid
from pathlib import Path

APPS = {'UAA': 'com.example.productimageapp', 'OAA': 'com.example.productimageappoptimizever'}


def adb(*args, binary=False, timeout=60):
    result = subprocess.run(['adb', *map(str, args)], capture_output=True, timeout=timeout)
    if result.returncode:
        stderr = result.stderr.decode(errors='replace')
        stdout = result.stdout.decode(errors='replace')
        raise RuntimeError(f'adb {args}: {stderr} {stdout}')
    return result.stdout if binary else result.stdout.decode(errors='replace')


def shell(*args):
    return adb('shell', *args)


def supports_offline_test(serial):
    """Local emulators and USB ADB survive guest network changes."""
    return bool(serial) and ':' not in serial and '._adb-tls-' not in serial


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
    """Use the final interval from Android top, not its first cumulative reading."""
    columns = None
    snapshots = []
    for line in text.splitlines():
        # Some Android toybox versions join the state and CPU column labels.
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


def quantile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[round((len(ordered) - 1) * fraction)]


def csv_write(path, rows):
    if not rows:
        return
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def median_field(rows, key):
    values = [float(row[key]) for row in rows
              if row.get(key) not in (None, '', '-1') and float(row[key]) >= 0]
    return stats.median(values) if values else None


def summarize_requests(rows):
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
        p95_ready_ms=quantile(latencies, .95),
        median_fetch_ms=median_field(successful, 'fetch_ms'),
        median_decode_ms=median_field(successful, 'decode_ms'),
        median_http_ms=median_field(successful, 'http_ms'),
        median_http_bytes=median_field(successful, 'http_bytes'),
        median_bitmap_kb=median_field(successful, 'kb'),
        memory_hits=memory_hits,
        disk_hits=disk_hits,
        network_results=sum(row.get('src') == 'NETWORK' for row in successful),
        cache_hit_pct=100 * (memory_hits + disk_hits) / len(successful) if successful else None,
    )


def summarize_device(samples, gfx):
    pss = [row['pss_kb'] for row in samples if row['pss_kb'] is not None]
    cpu = [row['cpu_pct'] for row in samples if row['cpu_pct'] is not None]
    # Sampled PSS is not the absolute memory peak; missing values stay empty.
    return dict(
        sampled_peak_pss_kb=max(pss) if pss else None,
        sampled_cpu_median_pct=stats.median(cpu) if cpu else None,
        sampled_cpu_peak_pct=max(cpu) if cpu else None,
        cpu_sample_count=len(cpu),
        frames=number(gfx, r'Total frames rendered:\s*(\d+)'),
        janky_frames=number(gfx, r'Janky frames:\s*(\d+)'),
        jank_pct=number(gfx, r'Janky frames:\s*\d+\s*\(([\d.]+)%\)'),
        sample_count=len(samples),
    )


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
        device_info = [
            shell('getprop', 'ro.product.model'),
            shell('getprop', 'ro.build.version.release'),
            size,
            shell('wm', 'density'),
            shell('dumpsys', 'battery'),
            shell('dumpsys', 'connectivity'),
        ]
        (self.out / 'device.txt').write_text('\n'.join(device_info))
        print('Output:', self.out, flush=True)

    def cold(self, pkg):
        shell('am', 'force-stop', pkg)
        result = shell('pm', 'clear', pkg)
        if 'Success' not in result:
            raise RuntimeError('pm clear failed: ' + result)

    def phase(self, app, tc, phase, rep, *, count=100, mode='NORMAL', offset=0, cold=False, restart=False, scroll=False):
        pkg = APPS[app]
        if cold:
            self.cold(pkg)
        elif restart:
            shell('am', 'force-stop', pkg)
        run = uuid.uuid4().hex
        dest = self.out / f'{rep:02d}-{app}-{tc}-{phase}'
        dest.mkdir()
        print(dest.name, flush=True)
        shell('dumpsys', 'gfxinfo', pkg, 'reset')
        # Device timestamps and process identity are preserved for verification.
        previous_pid = shell('pidof', pkg, '||', 'true').strip()
        start = time.monotonic()
        launch = shell(
            'am', 'start', '-W', '-f', '0x20000000', '-n', pkg + '/.MainActivity',
            '--ei', 'count', count, '--ei', 'seedOffset', offset,
            '--es', 'TEST_MODE', mode, '--es', 'runId', run,
        )
        dest.joinpath('launch.txt').write_text(launch)
        if 'Error:' in launch or 'Exception' in launch:
            raise RuntimeError(launch)
        pid = shell('pidof', pkg, '||', 'true').strip()
        samples, failures = [], []
        stop = threading.Event()
        def sample():
            i = 0
            while not stop.is_set():
                try:
                    mem = shell('dumpsys', 'meminfo', pkg)
                    dest.joinpath(f'mem-{i:03d}.txt').write_text(mem)
                    pss = number(mem, r'TOTAL PSS:\s*(\d+)')
                    if pss is None:
                        pss = number(mem, r'^\s*TOTAL\s+(\d+)\s')
                    # top reports a fresh one-second CPU interval for the app PID.
                    cpu_pct = None
                    try:
                        if pid.isdigit():
                            cpu = shell('top', '-b', '-n', '2', '-d', '1', '-p', pid)
                            dest.joinpath(f'cpu-{i:03d}.txt').write_text(cpu)
                            cpu_pct = parse_top_cpu(cpu, pid)
                            if cpu_pct is None:
                                failures.append(f'CPU sample {i}: no valid final top interval for PID {pid}')
                        else:
                            failures.append(f'CPU sample {i}: app PID unavailable or ambiguous')
                    except (RuntimeError, subprocess.TimeoutExpired) as e:
                        failures.append(f'CPU sample {i}: {e}')
                    samples.append({'elapsed_s': round(time.monotonic()-start, 3), 'pss_kb': pss, 'cpu_pct': cpu_pct})
                    i += 1
                except (RuntimeError, subprocess.TimeoutExpired) as e:
                    failures.append(str(e))
                    break
                stop.wait(self.args.sample_interval)
        thread = threading.Thread(target=sample, daemon=True)
        thread.start()
        try:
            if scroll:
                time.sleep(2)
                for _ in range(self.args.swipes):
                    x, y1, y2 = self.w // 2, int(self.h * .78), int(self.h * .25)
                    shell('input', 'swipe', x, y1, x, y2, 150)
                    time.sleep(.15)
            time.sleep(self.args.wait)
        finally:
            stop.set()
            thread.join()
        dest.joinpath('sample-errors.txt').write_text('\n'.join(failures))
        csv_write(dest/'samples.csv', samples)
        gfx = shell('dumpsys', 'gfxinfo', pkg)
        dest.joinpath('gfxinfo.txt').write_text(gfx)
        dest.joinpath('framestats.txt').write_text(shell('dumpsys', 'gfxinfo', pkg, 'framestats'))
        log = adb('logcat', '-d', '-v', 'threadtime', '-s', 'ImgMetric:I', 'AndroidRuntime:E', '*:S')
        # Do not clear the device's global log buffer. Filter by unique run ID.
        dest.joinpath('logcat.txt').write_text('\n'.join(line for line in log.splitlines() if ('run='+run+'|') in line or 'AndroidRuntime' in line))
        dest.joinpath('screen.png').write_bytes(adb('exec-out', 'screencap', '-p', binary=True))
        rows = parse_metrics(log, run)
        csv_write(dest/'requests.csv', rows)
        row = dict(
            app=app, tc=tc, phase=phase, repeat=rep, count=count, mode=mode, run=run,
            pid=pid, previous_pid=previous_pid,
            final_pid=shell('pidof', pkg, '||', 'true').strip(),
            marker_found=f'BENCH|run={run}|' in log,
        )
        row.update(summarize_requests(rows))
        row.update(summarize_device(samples, gfx))
        has_requests = any(row[key] for key in (
            'requests_ok', 'requests_error', 'requests_cancel',
        ))
        if not pid or row['final_pid'] != pid or not row['marker_found'] or not has_requests:
            row['review'] = 'CHECK_PROCESS_OR_LOG'
        else:
            row['review'] = 'MANUAL_REVIEW_REQUIRED'
        self.rows.append(row)
        csv_write(self.out/'summary.csv', self.rows)
        dest.joinpath('metadata.json').write_text(json.dumps(row, indent=2))

    def execute(self, app, tc, rep):
        phase = self.phase
        if tc == 'TC01':
            phase(app,tc,'cold',rep,cold=True)
        elif tc == 'TC02':
            phase(app,tc,'cold-prime',rep,cold=True)
            phase(app,tc,'memory-warm',rep)
            phase(app,tc,'disk-restart',rep,restart=True)
        elif tc == 'TC03':
            phase(app,tc,'fast-scroll',rep,cold=True,scroll=True)
        elif tc == 'TC04':
            phase(app,tc,'high-res',rep,cold=True,mode='HIGH_RES',scroll=True)
        elif tc == 'TC05':
            phase(app,tc,'online-prime',rep,cold=True)
            input('On the emulator/device, turn Wi-Fi AND mobile data OFF, then Enter. ')
            try:
                phase(app,tc,'offline-warm',rep)
                phase(app,tc,'offline-disk',rep,restart=True)
                phase(app,tc,'offline-uncached',rep,offset=10000)
            finally:
                input('Restore internet, verify online, then Enter. ')
        elif tc == 'TC06':
            phase(app,tc,'broken-url',rep,cold=True,mode='BROKEN_URL')
        elif tc == 'TC07':
            for count in (100,500,1000):
                phase(app,tc,f'count-{count}',rep,cold=True,count=count,scroll=True)
        shell('am', 'force-stop', APPS[app])


def compare(rows, out):
    grouped = {}
    for r in rows:
        if r['review'] == 'CHECK_PROCESS_OR_LOG':
            continue
        grouped.setdefault((r['tc'],r['phase'],r['count'],r['mode'],r['app']), []).append(r)
    metrics = ('first_ready_ms','median_ready_ms','p95_ready_ms','median_fetch_ms','median_decode_ms','median_http_ms','median_http_bytes','median_bitmap_kb','sampled_peak_pss_kb','sampled_cpu_median_pct','sampled_cpu_peak_pct','jank_pct','cache_hit_pct')
    comparisons = []
    for tc, phase, count, mode in sorted({k[:4] for k in grouped}):
        a, b = [grouped.get((tc,phase,count,mode,app),[]) for app in APPS]
        # Pair only equal repetitions with comparable completed process/log evidence.
        common = {r['repeat'] for r in a} & {r['repeat'] for r in b}
        if not common:
            continue
        for key in metrics:
            valid = {r['repeat'] for r in a if r.get(key) is not None} & {r['repeat'] for r in b if r.get(key) is not None} & common
            av, bv = [median_field([r for r in group if r['repeat'] in valid],key) for group in (a,b)]
            comparisons.append(dict(tc=tc,phase=phase,count=count,mode=mode,metric=key,paired_runs=len(valid),uaa_median=av,oaa_median=bv,
                improvement_pct=(100*(bv-av)/av if key=='cache_hit_pct' else 100*(av-bv)/av) if av is not None and av>0 and bv is not None else None))
    csv_write(out/'TC08-comparison.csv', comparisons)
    chart(comparisons, out)


def chart(rows, out):
    from html import escape
    keys = ('first_ready_ms', 'sampled_peak_pss_kb', 'jank_pct')
    for key in keys:
        data = [r for r in rows if r['metric']==key and r['paired_runs'] and r['uaa_median'] is not None and r['oaa_median'] is not None]
        if not data:
            continue
        maxval = max(1, max(max(r['uaa_median'],r['oaa_median']) for r in data))
        h = 75 + 64*len(data)
        svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="920" height="{h}" viewBox="0 0 920 {h}">', '<rect width="100%" height="100%" fill="white"/>', f'<text x="20" y="28" font-family="sans-serif" font-size="19">{escape(key)} | median of paired runs</text>', '<text x="20" y="48" font-family="sans-serif" font-size="13">UAA (gray) / OAA (blue) · manual verification required</text>']
        for i,r in enumerate(data):
            y=65+i*64
            label=escape(f"{r['tc']} {r['phase']} (n={r['paired_runs']})")
            svg.append(f'<text x="20" y="{y+20}" font-family="sans-serif" font-size="13">{label}</text>')
            for j,(value,color) in enumerate(((r['uaa_median'],'#64748b'),(r['oaa_median'],'#2563eb'))):
                w = value / maxval * 470
                yy = y + j * 23
                svg.append(f'<rect x="290" y="{yy}" width="{w:.2f}" height="17" fill="{color}"/><text x="{300+w:.2f}" y="{yy+13}" font-family="sans-serif" font-size="12">{value:.2f}</text>')
        svg.append('</svg>')
        (out/f'TC08-{key}.svg').write_text(''.join(svg))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', choices=['UAA','OAA','both'], default='both')
    parser.add_argument('--tc', nargs='+', choices=[f'TC{i:02}' for i in range(1,9)], default=['TC01','TC02','TC03','TC04','TC06','TC07','TC08'])
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--wait', type=float, default=20, help='Observation window after launch/swipes (seconds)')
    parser.add_argument('--swipes', type=int, default=8)
    parser.add_argument('--sample-interval', type=float, default=2)
    parser.add_argument('--out', default='benchmark-results')
    parser.add_argument('--confirm-clear-data', action='store_true', help='Allow pm clear of the two test apps only')
    args = parser.parse_args()
    if not args.confirm_clear_data:
        parser.error('This benchmark clears test-app data. Pass --confirm-clear-data to authorize.')
    if min(args.repeat, args.wait, args.swipes, args.sample_interval) < 1:
        parser.error('All numeric arguments must be positive; wait/sample interval >= 1.')
    if 'TC08' in args.tc and not any(tc != 'TC08' for tc in args.tc):
        parser.error('TC08 needs at least one measured scenario in the same run.')
    if 'TC05' in args.tc:
        print('TC05 supports local Emulator or USB ADB. Change the guest/device network manually.')
        serial = adb('get-serialno').strip()
        if not supports_offline_test(serial):
            parser.error('TC05 requires a local Emulator or USB ADB, not wireless ADB.')
    apps = list(APPS) if args.app=='both' else [args.app]
    for app in apps:
        if not shell('pm','path',APPS[app]).startswith('package:'):
            parser.error(f'{app} is not installed')
    runner = Runner(args)
    try:
        for rep in range(1,args.repeat+1):
            for tc in sorted(set(args.tc)-{'TC08'}):
                for app in (apps if rep%2 else apps[::-1]):
                    runner.execute(app,tc,rep)
    finally:
        if 'TC08' in args.tc:
            compare(runner.rows,runner.out)
        print('Results (manual verification required):',runner.out)


if __name__ == '__main__':
    main()
