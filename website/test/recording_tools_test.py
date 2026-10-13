"""Offline timing-policy and reproduction checks; never start a runner or browser."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

WEBSITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBSITE))
from recording_timeline import audit_timeline, validate_cadence, load_timeline, write_concat


def timeline(extra_gaps=()):
    stamps = [0.0]
    gaps = dict(extra_gaps)
    for i in range(600):
        stamps.append(stamps[-1] + gaps.get(i, 1/60))
    return {'frames': [{'file': f'{i:05d}.jpg', 'timestamp': t} for i,t in enumerate(stamps)],
            'endTimestamp': stamps[-1] + 1/60}


class RecordingTools(unittest.TestCase):
    def test_three_isolated_page_changes_are_allowed(self):
        validate_cadence(audit_timeline(timeline([(50,.234),(200,.3),(400,.3)])))

    def test_stalls_clusters_and_slow_capture_are_rejected(self):
        for gaps in [[(50,.301)],[(50,.1),(100,.1),(200,.1),(300,.1)],[(50,.1),(51,.1)],
                     [(i,.05) for i in range(600)],[(i,.041) for i in range(0,600,10)]]:
            with self.subTest(gaps=gaps[:4]), self.assertRaises(RuntimeError):
                validate_cadence(audit_timeline(timeline(gaps)))

    def test_saved_timestamps_rebuild_input_without_original_concat(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            data = timeline()  # timestamps are authoritative, independent of file modification time
            for frame in data['frames']:
                (folder/frame['file']).write_bytes(b'fixture')
            (folder/'timeline.json').write_text(json.dumps(data))
            write_concat(folder, load_timeline(folder))
            durations = [float(line.split()[1]) for line in (folder/'list.txt').read_text().splitlines()
                         if line.startswith('duration ')]
            self.assertAlmostEqual(sum(durations[:-1]), data['endTimestamp'], places=3)
            self.assertEqual(len(durations), len(data['frames'])+1)

    def test_legacy_frames_recover_an_explicitly_labelled_relative_timeline(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder/'list.txt').write_text("file 'a.jpg'\noption framerate 1000\nduration 0.017000\nfile 'b.jpg'\nduration 0.234000\nfile 'c.jpg'\nduration 0.010000\nfile 'c.jpg'\nduration 0.0333\nfile 'c.jpg'\n")
            data = load_timeline(folder)
            self.assertEqual(data['source'], 'legacy-concat-durations')
            self.assertEqual([f['timestamp'] for f in data['frames']], [0, .017, .251])
            self.assertAlmostEqual(data['endTimestamp'], .261)
            self.assertTrue((folder/'timeline.json').exists())

    def test_sheet_option_copies_requested_count_without_running_omr(self):
        spec = importlib.util.spec_from_file_location('measure_speed', WEBSITE/'measure_speed.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        def fake_run(scans, template, workers, out):
            self.assertEqual(len(list(scans.iterdir())), 5)
            self.assertEqual(scans.name, 'sheets-5')
            self.assertEqual(workers, 4)
            (out/'.crator').mkdir(parents=True)
            counts = {'total':5,'ok':5,'review':0,'error':0}
            (out/'.crator/run.json').write_text(json.dumps({'counts':counts}))
            return {'sheets':5,'whole':300.,'reading':300.,'wholeSeconds':1.,'seconds':1.,
                    'workers':{'processes':2,'threadsPerProcess':2}}
        cpu = {'Name':'fixture','NumberOfCores':4,'NumberOfLogicalProcessors':8}
        system = {'Caption':'Windows fixture','BuildNumber':'1','TotalVisibleMemorySize':8*1024*1024}
        with tempfile.TemporaryDirectory() as work, patch.object(module,'run_once',fake_run), \
                patch.object(module.subprocess,'check_output',side_effect=[json.dumps(cpu),json.dumps(system)]), \
                patch.object(sys,'argv',['measure_speed.py','--work',work,'--sheets','5','--workers','4',
                                         '--sample','samples/sample3/colored-thick-sheet/rgb-100-gsm.jpg',
                                         '--template','samples/sample3/colored-thick-sheet/template.json']):
            module.main()
            result = json.loads((Path(work)/'speed.json').read_text())
            self.assertEqual(result['sheets'],5)
            self.assertEqual(result['questions'],100)
            self.assertEqual(len(result['rounds']),3)
            self.assertEqual(result['memoryGB'],8)


if __name__ == '__main__':
    unittest.main()
