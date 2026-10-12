"""Reject a stuttering source capture or a non-30-fps encoded recording before publication."""
import argparse
import json
import subprocess
from pathlib import Path
from recording_timeline import audit_timeline, load_timeline, validate_cadence

ROOT = Path(__file__).resolve().parents[1]
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('name', nargs='?', default='workflow')
    args = parser.parse_args()
    folder = ROOT / 'website/.test-runtime/frames' / args.name
    timeline = load_timeline(folder)
    audit = audit_timeline(timeline)
    validate_cadence(audit)
    # Legacy concat durations describe the kept replay, not the original CDP capture.
    # Preserve its original capture audit instead of relabelling recovered durations.
    audit_file = 'replay-timing.json' if timeline.get('source') == 'legacy-concat-durations' else 'timing.json'
    (folder / audit_file).write_text(json.dumps(audit, indent=2) + '\n', encoding='utf-8')
    for suffix in ('','-m'):
        for ext in ('mp4','webm'):
            video = ROOT / f'website/assets/video/{args.name}{suffix}.{ext}'
            result = subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_packets',
                '-show_entries','packet=pts_time','-of','json',str(video)],check=True,capture_output=True,
                text=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            stamps = sorted(float(packet['pts_time']) for packet in json.loads(result.stdout)['packets'])
            assert len(stamps)>45, video
            gaps = [b-a for a,b in zip(stamps,stamps[1:])]
            assert all(abs(gap-1/30)<.0011 for gap in gaps), (video,min(gaps),max(gaps))
            duration = stamps[-1] - stamps[0] + 1/30
            assert abs(duration - (audit['duration'] + 1/30)) < .15, (video,duration,audit['duration'])
    print('PASS source frame cadence and constant 30-fps MP4/WebM, full and phone')
if __name__=='__main__': main()
