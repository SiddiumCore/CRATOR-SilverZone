# Reading speed measured on this PC

Measured 9 October 2026, before running the test suite. Windows `Get-CimInstance Win32_Processor` reports **Intel(R) Core(TM) i7-14700K**, **20 physical cores**, **28 logical processors**. This is a desktop processor, not a four-core laptop.

Sample: 300 copies cycling through the three permitted repository `samples/sample6/doc-scans/*.jpg` sheets. Template: `samples/sample6/template.json`, a roll-number bubble sheet, copied into the temporary folder without its diagnostic sample config. No real customer data was used. CSV and Excel output, the normal agent resource config, source runner and source/dev licensing mode. Default app budget for OMR alone, without AI/offline handwriting or JPG compression: **18 workers**, split into **9 processes × 2 threads** by the runner. No worker override or affinity setting.

| Run | Reading seconds | Reading sheets/min | Whole command seconds | Whole command sheets/min |
| --- | ---: | ---: | ---: | ---: |
| 1 | 2.532 | 7,108.5 | 3.098163 | 5,809.8939 |
| 2 | 2.233 | 8,059.9 | 2.649174 | 6,794.5709 |
| 3 | 2.249 | 8,003.1 | 2.656127 | 6,776.7852 |
| Median | 2.249 | 8,003.1 | 2.656127 | 6,776.7852 |

**Published rate: 6,776 sheets/minute**, rounded down from the median **whole-command** rate, which includes Python startup, reading and CSV/Excel export. Each run read 300 sheets: 0 unflagged, 300 review, 0 errors. This is a throughput measurement, not an accuracy claim. It excludes making scans, human review, handwriting, grading and checked-sheet generation. Repeated copies and disk cache can be faster than a varied real exam. Licensing-enforced release performance must still pass the release gate. No result from older research is used as the website's measured rate.

Reproduce (choose a fresh temporary directory; the script refuses an existing sample folder):

```powershell
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' website/measure_speed.py --work '<temporary-folder>/speed'
```

Each of the three timed commands uses the same arguments the agent uses:

```text
C:\Users\Siddh\.conda\envs\omr\python.exe main.py -i <temporary-folder>/speed/sample6-300 --outputDir <temporary-folder>/speed/round-N --template <temporary-folder>/speed/template.json --generic --numThreads 18 --formats csv,xlsx --resourceConfig templates/config.json
```

The actual measured command uses absolute repository paths for `main.py` and `templates/config.json` and the repository root as cwd. `website/measure_speed.py` calls the existing `tools.bench_speed.run_once` with those arguments, reads `run.json` and calculates the median of all three, not the best run. Raw results are in `website/speed.json`; runner logs and run records are under the external `scratchpad/codex/p7a_check/speed/` directory. Windows machine information comes from CIM, worker recommendation from `agent/cpu_budget.py`.
