import csv
import tempfile
from contextlib import nullcontext
from unittest.mock import patch
import xml.etree.ElementTree as ET
import run
import unittest
from pathlib import Path

from run import (compare, number, parse_metrics, parse_top_cpu,
                 summarize_device, summarize_requests, supports_offline_test)


class BenchmarkTests(unittest.TestCase):
    def test_log_filter(self):
        log = "\n".join([
            'I ImgMetric: IMGM|run=abc|id=1|ok=1|ms=12',
            'I ImgMetric: IMGM|run=other|id=1|ok=0',
            'I ImgMetric: IMGM|run=abc|id=2|ok=cancel',
        ])
        self.assertEqual([row['ok'] for row in parse_metrics(log, 'abc')], ['1', 'cancel'])

    def test_parse_numbers(self):
        self.assertEqual(number('TOTAL PSS: 12345', r'TOTAL PSS:\s*(\d+)'), 12345)
        self.assertIsNone(number('missing', r'TOTAL PSS:\s*(\d+)'))

    def test_offline_device_transport(self):
        self.assertTrue(supports_offline_test('emulator-5554'))
        self.assertTrue(supports_offline_test('USB1234'))
        self.assertFalse(supports_offline_test('192.168.1.2:5555'))
        self.assertFalse(supports_offline_test('adb-device._adb-tls-connect._tcp'))
        self.assertFalse(supports_offline_test(''))

    def test_request_summary(self):
        rows = [
            dict(scope='list', ok='1', id='1', t='40', ms='20', src='MEMORY_CACHE', decode_ms='-1'),
            dict(scope='list', ok='1', id='2', t='50', ms='30', src='NETWORK', decode_ms='10'),
            dict(scope='list', ok='cancel'),
            dict(scope='list', ok='0'),
            dict(scope='detail', ok='1'),
        ]
        summary = summarize_requests(rows)
        self.assertEqual(summary['requests_ok'], 2)
        self.assertEqual(summary['requests_cancel'], 1)
        self.assertEqual(summary['requests_error'], 1)
        self.assertEqual(summary['first_ready_ms'], 40)
        self.assertEqual(summary['median_ready_ms'], 25)
        self.assertEqual(summary['median_decode_ms'], 10)
        self.assertEqual(summary['cache_hit_pct'], 50)
        self.assertIsNone(summarize_requests([])['first_ready_ms'])

    def test_top_cpu_uses_final_interval(self):
        header = 'PID USER PR NI VIRT RES SHR S %CPU %MEM TIME+ ARGS'
        first = '123 u0_a1 20 0 1G 20M 4M S 90.0 0.1 0:02 app'
        second = '123 u0_a1 20 0 1G 20M 4M S 12.5 0.1 0:03 app'
        text = '\n'.join([header, first, header, second])
        self.assertEqual(parse_top_cpu(text, '123'), 12.5)
        self.assertIsNone(parse_top_cpu(text, '999'))
        self.assertIsNone(parse_top_cpu('\n'.join([header, first]), '123'))
        self.assertIsNone(parse_top_cpu(text + '\n' + header, '123'))
        self.assertEqual(parse_top_cpu(text.replace('12.5', '0.0'), '123'), 0.0)

    def test_top_cpu_android_joined_header(self):
        header = 'PID USER PR NI VIRT RES SHR S[%CPU] %MEM TIME+ ARGS'
        first = '8242 u0_a236 10 -10 16G 172M 98M S 173 4.4 0:01.95 app'
        second = '8242 u0_a236 10 -10 16G 176M 100M S 146 4.5 0:02.40 app'
        text = '\n'.join([header, first, header, second])
        self.assertEqual(parse_top_cpu(text, '8242'), 146.0)
        self.assertEqual(parse_top_cpu(text.replace('146', '0.0'), '8242'), 0.0)
        self.assertIsNone(parse_top_cpu(text + '\n' + header, '8242'))

    def test_device_summary(self):
        samples = [dict(pss_kb=100, cpu_pct=20), dict(pss_kb=200, cpu_pct=None)]
        result = summarize_device(samples, 'Total frames rendered: 10\nJanky frames: 2 (20%)')
        self.assertEqual(result['sampled_peak_pss_kb'], 200)
        self.assertEqual(result['sampled_cpu_peak_pct'], 20)
        self.assertEqual(result['cpu_sample_count'], 1)
        self.assertEqual(result['jank_pct'], 20)
        self.assertIsNone(summarize_device([], '')['sampled_peak_pss_kb'])

    def test_comparison(self):
        rows = [
            dict(app=app, tc='TC01', phase='cold', count=100, mode='NORMAL',
                 repeat=1, review='MANUAL_REVIEW_REQUIRED', first_ready_ms=ms)
            for app, ms in [('UAA', 100), ('OAA', 50)]
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            run.save_summary(rows, out)
            compare(rows, out)
            self.assertEqual({p.name for p in out.iterdir()}, {
                'summary.csv', 'TC08-comparison.csv', 'TC08-first_ready_ms.svg',
                'TC08-sampled_peak_pss_kb.svg', 'TC08-jank_pct.svg'})
            with (out / 'TC08-comparison.csv').open(encoding='utf-8-sig') as f:
                report = list(csv.DictReader(f))
            self.assertEqual(report[0]['Metric'], 'First Image Ready')
            self.assertEqual(report[0]['UAA'], '100.0')
            self.assertEqual(report[0]['OAA'], '50.0')
            self.assertEqual(report[0]['Improvement (%)'], '50.0')
            self.assertEqual(report[1]['Paired Runs'], '0')
            self.assertEqual(report[1]['UAA'], '')
            self.assertEqual(len(run.read_summary(out/'summary.csv', 3)), 2)
            for svg in out.glob('*.svg'):
                ET.parse(svg)

    def test_full_schedule(self):
        class Fake:
            args = type('Args', (), {'manual_network': False})()
            rows = []
            def phase(self, app, tc, phase, rep, **kwargs):
                self.rows.append(dict(app=app, tc=tc, phase=phase, repeat=rep,
                                      requests_ok=4, review='MANUAL_REVIEW_REQUIRED'))
        fake = Fake()
        with patch.object(run, 'shell', return_value=''), \
             patch.object(run, 'wait_network'), \
             patch.object(run, 'default_network', return_value=False), \
             patch.object(run, 'offline_network', side_effect=lambda *a: nullcontext()):
            for rep in range(1, 4):
                for tc in run.PHASES:
                    for app in run.APPS:
                        run.Runner.execute(fake, app, tc, rep)
        self.assertEqual(len(fake.rows), 84)
        self.assertEqual(len({(r['app'], r['tc'], r['phase'], r['repeat']) for r in fake.rows}), 84)

    def test_network_restore_on_interrupt(self):
        state = {'wifi': True, 'data': False}
        def shell(*args):
            if args[:2] == ('settings', 'get'):
                return str(int(state['wifi' if args[-1]=='wifi_on' else 'data']))
            if args[:2] == ('dumpsys', 'connectivity'):
                return 'Active default network: ' + ('100' if any(state.values()) else 'none')
            if args[0] == 'svc':
                state[args[1]] = args[2] == 'enable'
                return ''
            raise AssertionError(args)
        with patch.object(run, 'shell', side_effect=shell):
            with self.assertRaises(KeyboardInterrupt):
                with run.offline_network():
                    self.assertFalse(any(state.values()))
                    raise KeyboardInterrupt()
        self.assertEqual(state, {'wifi': True, 'data': False})

    def test_network_unknown_fails_closed(self):
        with patch.object(run, 'shell', return_value='unknown format'):
            with self.assertRaises(RuntimeError):
                run.default_network()

    def test_paired_context_and_zero_baseline(self):
        a = dict(app='UAA',tc='TC02',phase='memory-warm',count=100,mode='NORMAL',
                 repeat=1,review='MANUAL_REVIEW_REQUIRED',cache_hit_pct=0,wait_s=15)
        b = dict(a, app='OAA',cache_hit_pct=100)
        group = run.grouped_rows([a,b])
        self.assertEqual(run.paired(next(iter(group.values())), 'cache_hit_pct'), (0,100,1))
        group = run.grouped_rows([a,dict(b,wait_s=35)])
        self.assertEqual(run.paired(next(iter(group.values())), 'cache_hit_pct'), (None,None,0))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            compare([a,b],out)
            with (out/'TC08-comparison.csv').open(encoding='utf-8-sig') as f:
                row = next(r for r in csv.DictReader(f) if r['Metric']=='Cache Hit Rate')
            self.assertEqual(row['Improvement (%)'],'')
            self.assertEqual(row['Difference (pp)'],'100.0')

    def test_all_comparison_rows(self):
        rows = [dict(app=app,tc=tc,phase=phase,repeat=rep,count=100 if tc!='TC07' else int(phase.split('-')[1]),
                     mode='NORMAL',review='MANUAL_REVIEW_REQUIRED')
                for app in run.APPS for tc, phases in run.PHASES.items()
                for phase in phases for rep in range(1,4)]
        with tempfile.TemporaryDirectory() as tmp:
            compare(rows,Path(tmp))
            with (Path(tmp)/'TC08-comparison.csv').open(encoding='utf-8-sig') as f:
                self.assertEqual(len(list(csv.DictReader(f))), 68)

if __name__ == '__main__':
    unittest.main()
