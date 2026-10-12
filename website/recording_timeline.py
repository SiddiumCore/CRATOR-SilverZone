"""Persist capture timestamps and rebuild ffmpeg input without recording again."""
import json
from pathlib import Path


def audit_timeline(timeline):
    stamps = [frame['timestamp'] for frame in timeline['frames']]
    gaps = [(b - a) * 1000 for a, b in zip(stamps, stamps[1:])]
    ordered = sorted(gaps)
    isolated = [{'afterFrame': i, 'milliseconds': gap} for i, gap in enumerate(gaps) if gap > 50]
    return {'frames': len(stamps), 'duration': timeline['endTimestamp'] - stamps[0],
            'p95GapMs': ordered[int((len(ordered)-1)*.95)] if gaps else 0,
            'maxGapMs': max(gaps, default=0), 'minGapMs': min(gaps, default=0),
            'captureFps': (len(stamps)-1) / max(.001, stamps[-1]-stamps[0]),
            'isolatedGaps': isolated, 'outputFps': 30}


def validate_cadence(audit):
    isolated = audit['isolatedGaps']
    adjacent = any(b['afterFrame'] - a['afterFrame'] <= 1 for a, b in zip(isolated, isolated[1:]))
    if (audit['minGapMs'] <= 0 or audit['captureFps'] < 29.5 or audit['p95GapMs'] > 40
            or audit['maxGapMs'] > 300 or len(isolated) > 3 or adjacent):
        raise RuntimeError(f'Recording cadence failed; keep frames for review: {audit}')


def load_timeline(folder):
    folder = Path(folder)
    saved = folder / 'timeline.json'
    if saved.exists():
        return json.loads(saved.read_text(encoding='utf-8'))
    # Old captures kept six-decimal durations, but not absolute CDP timestamps.
    # Recover their relative timeline once; label its provenance honestly.
    lines = (folder / 'list.txt').read_text(encoding='utf-8').splitlines()
    frames, stamp, seen, current = [], 0.0, set(), None
    for line in lines:
        if line.startswith("file '"):
            name = Path(line[6:-1]).name
            if name in seen:
                break  # trailing duplicate entries are concat terminators
            seen.add(name)
            current = {'file': name, 'timestamp': stamp}
            frames.append(current)
        elif line.startswith('duration ') and current:
            stamp += float(line.split()[1])
    if len(frames) < 2:
        raise ValueError(f'No usable saved capture timeline in {folder}')
    timeline = {'version': 1, 'source': 'legacy-concat-durations',
                'steady': 'option framerate 1000' in lines,
                'endTimestamp': stamp, 'frames': frames}
    saved.write_text(json.dumps(timeline, indent=2) + '\n', encoding='utf-8')
    return timeline


def write_concat(folder, timeline):
    folder = Path(folder).resolve()
    lines = []
    frames = timeline['frames']
    for i, frame in enumerate(frames):
        path = (folder / frame['file']).resolve()
        if path.parent != folder or not path.is_file():
            raise ValueError(f'Invalid saved frame: {frame["file"]}')
        following = frames[i+1]['timestamp'] if i+1 < len(frames) else timeline['endTimestamp']
        # A millisecond input timebase preserves actual durations before 30-fps resampling.
        lines.append(f"file '{path.as_posix()}'\noption framerate 1000\nduration {max(following-frame['timestamp'], .001):.6f}")
    last = (folder / frames[-1]['file']).as_posix()
    lines += [f"file '{last}'\noption framerate 1000\nduration 0.0333",
              f"file '{last}'\noption framerate 1000"]
    (folder / 'list.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
