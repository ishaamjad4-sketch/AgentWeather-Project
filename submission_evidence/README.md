# Submission evidence

## Dashboard

Screenshots were captured from the [public dashboard](https://agentweather-gujranwala.streamlit.app/)
in Microsoft Edge on 29 December 2026. Browser tabs and the sidebar were
cropped out.

- [Live forecast](dashboard-forecast.png) shows the forecast summary.
- [Model evaluation](dashboard-evaluation.png) shows temperature errors across evaluation blocks. The final block was previously examined.
- [Agent activity](dashboard-activity.png) shows the archived workflow snapshot dated 21 December. It is historical evidence.

## Cloud workflow logs

- [Run 44](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52486395506)
  succeeded with manually requested cloud training.
- [Run 45](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52494877460)
  succeeded with the read-only registry check. Its verification step reported
  all three expected feature groups present and one registered model version
  in AgentWeatherGujranwala.
- [Run 42](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52431282499)
  was scheduled and failed on a compact timestamp in the drift check. The
  subsequent fix explicitly parses that format and has regression coverage.
- [Run 48](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52498582522)
  succeeded with a manually requested live forecast and cloud synchronization.
  The drift check reported no retraining request. It logged 192 invalid
  timestamps from legacy rows, which the subsequent ledger restoration fix
  recovers using the original field mapping.
- [Run 49](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52500365841)
  succeeded after that change. Its drift check reported no new retraining
  request and still logged 192 invalid timestamps. Scoring coverage needs
  further review.

## Awaiting verification

- Successful automatic daily training on the 02:30 UTC schedule.
- A genuine drift request linked to a completed cloud training run. The
  historical completed record has no trigger provenance.

These links open the original GitHub Actions logs. Manual training and registry
verification do not establish a successful scheduled training run.
