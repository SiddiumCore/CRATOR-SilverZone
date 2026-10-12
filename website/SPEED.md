# Measured reading speed

Measured by Claude on the idle PC on **13 October 2026**: Intel Core i7-14700K,
**20 physical cores / 28 threads**, **64 GB RAM**, **Windows 11 Pro, build 26200**.
Windows reports 68,448,137,216 usable memory bytes. The published rate is
**13,666 sheets a minute**, the floor of the median whole-command rate across three runs.
The hourly projection is **8,19,960 sheets** (published rate × 60).
A faster PC can go even faster.

## Sheet and method

Each batch contains **5,000 copies** of the repository image
`samples/sample3/colored-thick-sheet/rgb-100-gsm.jpg`, read with its existing
`samples/sample3/colored-thick-sheet/template.json`. The sheet has **100 questions**,
verified directly from the template's ten `QTYPE_MCQ4` blocks: Q1–10, Q11–20,
Q21–30, Q31–40, Q41–50, Q51–60, Q61–70, Q71–80, Q81–90 and Q91–100.
The previous 160-question description was incorrect. There are no barcode or
handwriting boxes in this template. The image's personal-information area is
already obscured in the repository. No real student data was used.

The app's Maximum setting requests **27 workers**; the runner chose **12 processes ×
2 threads**. Each trial is a complete `main.py --generic` command: **Python start-up,
reading, CSV and Excel export included**. OMR only; no AI, handwriting, grading,
checked-sheet generation or image compression. The three runs were sequential
on the idle PC. All **15,000 sheets** returned OK: **0 review, 0 error**.
OK is a reading status, not a guarantee of answer accuracy.

| Run | Sheets | Reading seconds | Reading sheets/min | Whole command seconds | Whole command sheets/min |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 5,000 | 18.469 | 16,243.7 | 22.968719 | 13,061.2423 |
| 2 | 5,000 | 17.378 | 17,263.6 | 21.934236 | 13,677.2485 |
| 3 | 5,000 | 17.364 | 17,276.8 | 21.951596 | 13,666.4322 |
| Median | 5,000 | 17.378 | **17,263.6** | **21.951596** | **13,666.4322** |

The headline floors the published rate to the thousand: **Over 13,000 OMR sheets
a minute. On just one PC.** The hero is an illustrative **example** of 5,000 sheets,
advancing at the published whole-command rate: `5,000 × 60 / 13,666 = 21.95229` seconds.
Its ranking uses deterministic made-up results. The separate 108-second workflow
video shows actual app interaction with 5,000 distinct synthetic scans and includes
review and grading; it is not the timed sample benchmark.

Repeated identical copies and disk cache can be faster than varied exam sheets.
Scanning, human review and grading are outside this benchmark. Sheets with barcodes
or handwriting boxes take a little longer. Processor, disk, memory and background
work affect throughput. The hourly figure projects a short batch, not an hour-long test.

## Reproduce

Use a fresh external output directory. The script refuses an existing copy folder.
It defaults to 300 sheets; this measurement explicitly selects 5,000 and 27 workers.
From the repository root, the exact reproduction command is:

```powershell
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -B website/measure_speed.py --work '<fresh-external-folder>/speed-5000' --sample samples/sample3/colored-thick-sheet/rgb-100-gsm.jpg --template samples/sample3/colored-thick-sheet/template.json --sheets 5000 --workers 27
```

The script uses `tools.bench_speed.run_once` and launches this runner command three
times, replacing `N` with 1, 2 and 3 and resolving paths to absolute paths:

```text
C:\Users\Siddh\.conda\envs\omr\python.exe <repository>/main.py -i <fresh-external-folder>/speed-5000/sheets-5000 --outputDir <fresh-external-folder>/speed-5000/round-N --template <repository>/samples/sample3/colored-thick-sheet/template.json --generic --numThreads 27 --formats csv,xlsx --resourceConfig <repository>/templates/config.json
```

It keeps all three results and publishes the floor of their median, not the best run.
The owner supplied Claude's raw results at
`C:/Users/Siddh/AppData/Local/Temp/claude/d--AI-Models-OMR-CRATOR-GENERIC-MODE-OMR/c5a55591-4a37-4fb2-b911-35d9d12f0e9a/scratchpad/speed_work/speed.json`.
`website/speed.json` preserves those raw CPU, memory, worker and trial values and adds
the date, Windows details, installed RAM and verified question count for the site.
This website review imported those results; it did not rerun an all-core benchmark.

## Separate installed TEST release comparison

The installed TEST release was checked on a separate 300-sheet release-gate test:
whole-command median **4.210158 s built / 4.363047 s source**, **3.5% faster**.
Source: `Knowledge/CRATOR/04_Runbooks/Test and Release Gates.md` at commit `e79c9e7`
on branch `launch`; `LEGAL_CLAIMS.md` C84 records the evidence. That test used a
different sheet, one warmup and three alternating paid TEST trials, `--skipExport`,
and 2 processes × 2 threads. It does not remeasure the published 13,666/min rate.
