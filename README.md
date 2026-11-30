# Clutter Check Study

Behavioral task for the 9.66 project "What Needs Checking Before We Act?". Participants see six objects with
uncertain positions and two placement sites, may reveal up to two objects, then answer fits / collides.

- `index.html`: the whole experiment (stimulus generator, trial flow, saving).
- `build.sh`: wraps it into `docs/index.html`, the GitHub Pages site.
- `docs/config.js`: `window.STUDY_API`, the URL responses are POSTed to.
- `backend/Code.gs`: Google Apps Script that appends each submission to a Google Sheet.
- `backend/load_responses.py`: sheet CSV to one JSON list (last save per participant).

## Collecting data

1. Create a Google Sheet, open Extensions > Apps Script, paste `backend/Code.gs`.
2. Deploy > New deployment > Web app, execute as "Me", access "Anyone". Copy the `/exec` URL.
3. Put the URL in `docs/config.js`, commit and push.

With `STUDY_API` empty, participants get a response code to copy and send back instead.

## Links

Add `#a` or `#b` to the study link to fix the counterbalancing group; without it the group is random.

## Design

24 layouts, 6 per condition for each group, half fit and half collide in every condition:

| condition  | objects at the cued site                      | nearest object can change the answer |
|------------|-----------------------------------------------|--------------------------------------|
| critical   | near decoy, one boundary-crossing, far filler | no                                   |
| critical2  | near decoy, two boundary-crossing             | no                                   |
| congruent  | nearest is boundary-crossing, two fillers     | yes                                  |
| congruent2 | nearest boundary-crossing, a second, filler   | yes                                  |

True centers are sampled uniformly inside each region conditional on the designed outcome, so outcomes are
balanced rather than drawn from the uniform prior.

## Experiment 2

Same page, served at `/exp2/` (the page sets `STUDY_EXP = 2`; on the artifact the link ends in `#exp2`).

- One placement site in the middle of the table, six objects, two checks.
- 8 trials per participant after 2 practice trials. 3 or 4 objects have an uncertainty region that crosses the collision boundary, so two checks cannot settle every trial.
- Layouts are fixed and come from `node tools/gen_exp2.cjs`, which writes `tools/exp2_layouts.json` (pasted into `index.html` as `E2`) and prints, per layout, each crossing object's distance, region radius and collision probability.
- Every layout follows one pattern (`farP`): the nearest crossing object has a small region that barely reaches the boundary (collision probability 0.06 to 0.15), and a farther object with a big region is the most likely to collide (0.20 to 0.26). The generator can also make `nearP` layouts, where the nearest object is the most likely to collide.
- True centers are drawn fresh for every participant, independent and uniform in each region, and are stored with the trial (`tx`, `ty`). They are redrawn only if two object bodies would overlap (under 6% of draws in every layout).
- Rows from this experiment have `E2` in the sheet's group column and `"exp": 2` in the JSON.

## Analysis

```
python3 backend/load_responses.py data/responses.csv > data/responses.json   # sheet exported as CSV
python3 analysis/analyze.py data/responses.json        # tables + analysis/results.json
python3 analysis/figures.py                            # analysis/fig_*.png, one file per figure
python3 analysis/tables.py                             # analysis/tables/*.csv and *.tex
```

`analysis/models.py` holds the models (task-directed, largest overlap area, nearest-first, uniform). `analyze.py` takes `--exclude-sid PREFIX` and `--max-uncued FRACTION` to drop participants. Response data and results are not kept in this repository.
