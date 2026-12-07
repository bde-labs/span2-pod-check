# span2-pod-check

Find the margin report lines that do not add up: SPAN 2 style pod sums, SOM floors, long option value caps and initial margin ratios.

[![Checks](https://github.com/bde-labs/span2-pod-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/span2-pod-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

**An engineering checker on made-up data, not margin or investment advice.**

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/span2-pod-check span2-pod-check path/to/report.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/span2-pod-check
span2-pod-check path/to/report.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/span2-pod-check.git && cd span2-pod-check
python3 -B -m span2_pod_check samples/clean.json
python3 -B -m span2_pod_check samples/pod_sum.json
bash check
```

Output of `python3 -B -m span2_pod_check samples/pod_sum.json` (exit code 1):

```text
samples/pod_sum.json P-1 pod-sum error: computed raw margin 1240.00, reported 1250.00
samples/pod_sum.json P-2 alpha-range error: alpha 1.5 is outside 0 to 1
samples/pod_sum.json P-4 pod-sum error: computed raw margin 1240.00, reported 1240.02
pods: 4, findings: 3
```

This is an engineering checker on **made-up** margin reports shaped like the ones CME Group describes for its SPAN 2 margin system. It recomputes the plain arithmetic around the risk numbers and lists every line that does not add up. It never computes HVaR, SVaR, liquidity or concentration charges, and it is not margin, trading or investment advice. It checks internal consistency against a 2023 vendor description (the CME SPAN 2 Margin Framework deck, April 2023, whose examples are hypothetical), not CME's current rulebook. Python 3 standard library only, no network, no files written.

## Use

    python3 -B -m span2_pod_check REPORT_JSON
    bash check

The file is UTF-8 JSON of at most 1,000,000 bytes: `{"account_type": "speculator", "pods": [...]}`. Each pod has exactly the keys `pod_id`, `alpha`, `hvar`, `svar`, `vum`, `tlc`, `som`, `market_risk`, `raw_margin_reported`, `maintenance_reported`, `initial_reported`, `long_option_value`, `positions`, `product_groups` and `implied_offset_reported` (see `samples/`). `positions` is a list of `{"kind", "style"}` with kind long_option, short_option or future and style equity, futures or null. `product_groups` is a list of `{"id", "market_risk"}`. Numbers are JSON numbers read as `decimal.Decimal`, with at most 4 decimals and at most 1,000,000,000 in size; money is rounded half-up to cents and compared with a tolerance of 0.01. Pods are 1 to 200, ids are 1 to 20 letters, digits, - or _ and unique. A wrong shape, a repeated key, NaN or a bad number exits 2.

Output is one line per finding, `<file> <pod_id> <reason-code> error: <text>`, then `pods: N, findings: F`. Exit 0 with no finding, 1 with at least one, 2 for bad input or usage.

## Checks

- pod-sum: raw = alpha * hvar + (1 - alpha) * svar + vum + tlc must match `raw_margin_reported` within 0.01. alpha-range: `alpha` outside 0 to 1 is reported and the pod-sum check is skipped for that pod (the reported raw is used for the later checks).
- som-floor and maintenance-mismatch: `maintenance_reported` must equal max(raw, som). A value below `som` is som-floor; any other difference is maintenance-mismatch.
- lov-cap-not-allowed and lov-cap-exceeded: the cap min(maintenance, long_option_value) applies only when the pod has at least one position and every position is a long option with style equity. If it does not apply and the pod reports `long_option_value` as maintenance where that would bind, it is lov-cap-not-allowed. If it applies and maintenance is more than `long_option_value`, it is lov-cap-exceeded.
- initial-margin: `initial_reported` must equal 1.10 times `maintenance_reported` for speculator and equal `maintenance_reported` for hedge or member. An unknown `account_type` is one account-type finding with pod id - and the initial check is skipped.
- implied-offset: `implied_offset_reported` must equal the pod `market_risk` minus the sum of its product groups' `market_risk`. This is this tool's declared sign convention; CME's deck does not state one.

## Open facts and the choices made here

The deck gives no value or range for alpha, so alpha is an input. The deck's long option value equation did not extract cleanly, so the cap follows the deck's sentence and its two stated conditions. Whether the 1.1x ratio is unchanged after April 2023 was not checked. The cross-model offset is not modelled. Out of scope: any VaR or stress scenario, legacy SPAN risk arrays, liquidity and concentration calibration, CME CORE or its API, and exchange margin rate sets.


## Contributing

Bug reports, new made-up samples and rule fixes are welcome. Open an issue at https://github.com/bde-labs/span2-pod-check/issues or start a thread at https://github.com/bde-labs/span2-pod-check/discussions. Run `bash check` before you send a pull request.
