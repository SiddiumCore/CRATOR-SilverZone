# Measured reading speed

Measured 9 October 2026 on **Intel(R) Core(TM) i7-14700K**, **20 physical cores**, **28 logical processors**, reported by Windows `Get-CimInstance Win32_Processor`. Both measurements use this desktop PC. The four-worker figure is a comparison using reduced parallel processing, not a test of a separate four-core school PC. Processor generation, disk, memory and background work can change the result.

## Sheet and method

A one-page, **160-question bubble sheet** supplied in the repository was selected after checking the repository examples with their existing templates. Its personal-information area is already obscured in the repository image. No template, answer, recognition threshold or review flag was changed to make it pass. Each timed batch contains 300 copies of that same image. Every timed run returned **300 ok, 0 review, 0 error** in `.crator/run.json`; this is a reading-status check, not a guarantee of answer accuracy.

The source image is `samples/sample3/colored-thick-sheet/rgb-100-gsm.jpg`, with its existing `template.json`. The external `probe/probes.json` records all 17 template checks and their per-image statuses. The former roll-number sample was replaced because clean alternatives exist.

The method remains three real app-runner commands for each setting, CSV and Excel output enabled, OMR only, no AI, no offline handwriting, no grading or image compression. The app's current CPU budget recommends **18 workers**, split into **9 processes × 2 threads**. The second measurement explicitly requests **4 workers**, split into **2 processes × 2 threads**. Worker count limits parallel processing; CPU affinity is not changed.

The published number is the **floor of the median whole-command rate**, including Python startup, reading and CSV/Excel export. Reading-phase rates are recorded separately. The runs were sequential, before the test suite and local browser servers were started.

| Setting | Run | Reading seconds | Reading sheets/min | Whole command seconds | Whole command sheets/min |
| --- | ---: | ---: | ---: | ---: | ---: |
| Default | 1 | 1.506 | 11,955.6 | 2.085490 | 8,631.0635 |
| Default | 2 | 1.421 | 12,668.8 | 2.012821 | 8,942.6730 |
| Default | 3 | 1.402 | 12,842.8 | 1.986283 | 9,062.1528 |
| Default | Median | 1.421 | 12,668.8 | 2.012821 | **8,942.6730** |
| Four workers | 1 | 2.840 | 6,339.1 | 3.431806 | 5,245.0511 |
| Four workers | 2 | 2.395 | 7,516.1 | 2.998993 | 6,002.0151 |
| Four workers | 3 | 2.376 | 7,574.6 | 2.969472 | 6,061.6841 |
| Four workers | Median | 2.395 | 7,516.1 | 2.998993 | **6,002.0151** |

**Published: 8,942 sheets/minute at the default setting; 6,002 sheets/minute with four workers.** Repeated copies and disk cache can be faster than varied exam sheets. Scanning, human review, handwriting, grading and checked-sheet generation are outside the timing.

The installed TEST release has also been checked: on a separate 300-sheet release-gate test,
the whole-command median was **4.210158 s built / 4.363047 s source**, or **3.5% faster**.
Source: `Knowledge/CRATOR/04_Runbooks/Test and Release Gates.md` at commit `e79c9e7` on branch `launch`;
`LEGAL_CLAIMS.md` C84 records the evidence. That test used a different sheet, one warmup and three
alternating paid TEST trials, `--skipExport`, and 2 processes × 2 threads. It checks the packaged
runner against source; it does not remeasure the two published rates above.

## Reproduce

Use fresh external output directories. The script refuses an existing scan-copy folder. From the repository root:

```powershell
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -B website/measure_speed.py --work '<external-folder>/probe' --probe-samples
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -B website/measure_speed.py --work '<external-folder>/speed-default' --sample samples/sample3/colored-thick-sheet/rgb-100-gsm.jpg --template samples/sample3/colored-thick-sheet/template.json
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -B website/measure_speed.py --work '<external-folder>/speed-four' --sample samples/sample3/colored-thick-sheet/rgb-100-gsm.jpg --template samples/sample3/colored-thick-sheet/template.json --workers 4
```

Each of the three timed commands per setting follows the agent's runner arguments:

```text
C:\Users\Siddh\.conda\envs\omr\python.exe <repository>/main.py -i <external-folder>/speed-default/sheets-300 --outputDir <external-folder>/speed-default/round-N --template <repository>/samples/sample3/colored-thick-sheet/template.json --generic --numThreads 18 --formats csv,xlsx --resourceConfig <repository>/templates/config.json
```

For the second setting, replace `speed-default` with `speed-four` and `--numThreads 18` with `--numThreads 4`. Commands use absolute paths and the repository root as their working directory. `website/measure_speed.py` uses the existing `tools.bench_speed.run_once` timer, then reads the real run records. It reports the median of all three runs, not the best result. `website/speed.json` contains both sets of raw results and the sheet description.

The measured output directories, runner logs and probe records are under the requested external `scratchpad/codex/p7a_review/` directory, in `probe/`, `speed-default/` and `speed-four/`. No customer data or Google request was used.
