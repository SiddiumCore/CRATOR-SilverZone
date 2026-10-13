# Measured reading speed

The published rate is **6,225 sheets a minute**, the floor of **6,225.4 sheets a
minute** that CRATOR showed in the 5,000-sheet walkthrough video. The owner chose
this run on 13 October 2026. The hourly projection is **3,73,500 sheets**
(published rate × 60). A faster PC can go even faster.

## Published walkthrough run

Same PC: Intel Core i7-14700K, **20 physical cores / 28 threads**, **64 GB RAM**,
**Windows 11 Pro, build 26200**. Windows reports 68,448,137,216 usable memory bytes.
The recording finished at **03:05 IST on 13 October 2026**. Its saved run record is
`website/.test-runtime/visual-demo/Final Exam 2026 - 5000 synthetic/.crator/run.json`.

The batch contains **5,000 synthetic sheets** of the walkthrough's **100-question
Final Exam 2026 sheet, with a barcode, roll number and set**. Maximum requests
**27 workers**; the runner used **12 processes × 2 threads**. CRATOR recorded
**48.189 seconds of reading**, **6,225.4 sheets/min**, **4,996 OK, 4 review, 0 error**,
while the screen was being captured. OK is a reading status, not an accuracy guarantee.
This is the reading time CRATOR showed, rather than a whole-command or end-to-end
timing; scanning, human review and grading are outside it.

`website/speed.json` keeps this single run, the hardware/date, and the plain Sheet
and Timing lines printed by the PC panel. The headline uses the published rate:
**Scan over 6,225 sheets in just a minute. Your work 11X faster.** "11X" compares with
dedicated OMR scanning machines: the fastest rated model we found reads 15,000 sheets an hour
(Scantron iNSIGHT 1500c, https://www.scantron.com/product/insight-1500c), which is 250 a minute.
CRATOR's 6,225 a minute is about 25 times that, so 11 times is conservative. The machine's
rating includes feeding the paper; CRATOR's timing starts from scanned images. The hero's
illustrative 5,000-sheet example advances at `5,000 × 60 / 6,225 = 48.19277` seconds,
about 48 seconds. Its ranking uses deterministic made-up results. The actual
108-second workflow video also includes interaction, review and grading.

Processor, disk, memory, sheet contents and background work affect throughput.
The hourly figure projects a short batch, rather than an hour-long test.

## Extra measurement: no-barcode sample (not advertised on the site)

Claude also measured three sequential 5,000-copy runs on the idle PC on
13 October 2026. Their median whole-command rate is **13,666.4322/min**, floored
to **13,666/min**. This is an extra measurement, not the published website rate.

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

## Reproduce the extra no-barcode measurement

Use a fresh external output directory. The script refuses an existing copy folder.
It defaults to 300 sheets; the extra measurement explicitly selects 5,000 and 27 workers.
From the repository root, the exact reproduction command is:

```powershell
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -B website/measure_speed.py --work '<fresh-external-folder>/speed-5000' --sample samples/sample3/colored-thick-sheet/rgb-100-gsm.jpg --template samples/sample3/colored-thick-sheet/template.json --sheets 5000 --workers 27
```

The script uses `tools.bench_speed.run_once` and launches this runner command three
times, replacing `N` with 1, 2 and 3 and resolving paths to absolute paths:

```text
C:\Users\Siddh\.conda\envs\omr\python.exe <repository>/main.py -i <fresh-external-folder>/speed-5000/sheets-5000 --outputDir <fresh-external-folder>/speed-5000/round-N --template <repository>/samples/sample3/colored-thick-sheet/template.json --generic --numThreads 27 --formats csv,xlsx --resourceConfig <repository>/templates/config.json
```

It keeps all three results and writes the floor of their median to its own output speed.json, not the best run. This extra measurement does not set the website rate.
The owner supplied Claude's raw results at
`C:/Users/Siddh/AppData/Local/Temp/claude/d--AI-Models-OMR-CRATOR-GENERIC-MODE-OMR/c5a55591-4a37-4fb2-b911-35d9d12f0e9a/scratchpad/speed_work/speed.json`.
The three trial values are preserved in the table above. `website/speed.json` now holds the walkthrough run used on the site.
This website review imported those results; it did not rerun an all-core benchmark.

## Separate installed TEST release comparison

The installed TEST release was checked on a separate 300-sheet release-gate test:
whole-command median **4.210158 s built / 4.363047 s source**, **3.5% faster**.
Source: `Knowledge/CRATOR/04_Runbooks/Test and Release Gates.md` at commit `e79c9e7`
on branch `launch`; `LEGAL_CLAIMS.md` C84 records the evidence. That test used a
different sheet, one warmup and three alternating paid TEST trials, `--skipExport`,
and 2 processes × 2 threads. It does not remeasure the published 6,225/min rate.
