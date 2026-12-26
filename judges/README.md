# LongChang report judgments

Each of the three judges reviewed the same 690 reports. The JSON files contain 2,070 final decisions. Explanations are recorded in Chinese, as requested by the scoring prompt. Report IDs identify the same run across the three files.

## Inspect a report

Select a judge under the main results chart. Select an experiment, explorer and scene, then choose a run. The detail view shows the judge's explanation, the reference law and grading criteria, the explorer's instructions, and the original observations for each cited turn. Switching judges keeps the same report selected. A note marks reports affected by the separate execution check.

## Recalculate the results

Run the following command in the directory containing this file with Python 3.12. No external dependencies, network access or model calls are needed.

```bash
python verify.py
```

The script joins the three files by `episode_id`, checks that the judges received the same input for each report, reconstructs scores from the final decisions and compares them with the published summaries. It also recalculates the paired interval, agreement and ranking sensitivity. The command uses recorded responses. Generating new responses can produce different decisions.

| Experiment | Reports | Scope |
| --- | ---: | --- |
| Free exploration | 540 | 12 models × 15 scenes × 3 runs. The normal scene accounts for 36 reports. |
| Explicit research goal | 45 | GPT-6-Astra searches for at most one hidden law with no scene-specific clue. |
| No apparatus construction | 45 | GPT-6-Astra has 100 turns with construction disabled. |
| 500-turn limit | 45 | GPT-6-Astra can stop before the limit. |
| Scene evolution | 15 | Three fresh runs in each of two source and three evolved scenes. |

The first four conditions use the same 15 base scenes. The baseline in the controlled comparisons reuses the corresponding 45 free explorations. The source runs in the evolution experiment are separate.

## Files and interpretation

- [GPT-6.3-Astra](gpt-6.3-astra.json), [DeepSeek-Flash](deepseek-flash.json) and [Gemini-3.7-Flash](gemini-3.7-flash.json) contain the final structured judgments, derived scores and attempt counts. The 36 decisions requiring format correction each count once. The original input fingerprint is shared across judges. It refers to the archived scoring request before any export formatting.
- [Reference data](reference.json) contains the common scoring prompt, format repair prompt, explorer instructions, laws and scene rubrics.
- [Study data](study.json) includes activity counts, model summaries and flagged turns. The official scores use the original votes. In the separate execution check, a report fails if it claims success for an action that the parser rejected with no elapsed time or change in object states.
- The project page serves the main study traces under `data/result-evidence/records/` and the 150 additional traces under `judges/records/`. Each gzip file is named by report ID. The compact judge kit includes scores and code. The experiment records are available separately from the project page.
- `C` indicates whether the judge accepts the proposed law. `S` indicates support for the claims. `D` equals 1 only if this judge accepts both checks for this report. For the normal control, the only reported score is `R`, which equals 1 for a rejection. The paper averages the number of rejections across judges.
- For the main table, the three votes per report are averaged within each of three repeats over the 14 altered scenes. The table reports the mean and sample standard deviation of the three repeat scores. Mean run length includes all 15 scenes. The paired bootstrap uses the same resampled scenes for both prompts and keeps all runs and votes for each scene together.

## Evaluate a new session

The `judge/` directory contains the standalone report evaluator. Its scoring and validation logic match the experiment evaluator. It reads a complete `session.json`, including the reference law, implementation, observations and report. The smaller browser trace contains only a subset of those fields. For a complete session, extract the main study archive available below the chart.

Set `BASE_URL` to an OpenAI-compatible API endpoint including its version path, and set `API_KEY` in the environment. Running this command sends the report, reference law and recorded experiment to that endpoint and may incur charges.

```bash
python judge/eval.py path/to/session.json --judge-model gpt-6.3-astra --output evaluation.json
```

Use a separate output path for each judge. The paper uses the binary fields in `judgement`. The optional action-cost score in `scorecard` is a different metric and is excluded from the discovery rates.
