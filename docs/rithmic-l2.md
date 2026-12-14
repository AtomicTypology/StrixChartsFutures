# Rithmic Test Level 2 verification

Use the CME ES front month for the Rook replay project. This is a read-only check of aggregate price levels. It cannot verify individual orders, queue position, exchange latency or gap-free recording.

1. The probe uses the Rithmic Test example gateway rituz00100.rithmic.com on port 443. Check TLS and request the system list without credentials. Stop if Rithmic Test is absent.
2. Use a private credential. Use a terminal with a synced clock and accept the test name PromptCreative:Rook or enter a provider-specified name. Connect only to the ticker plant and resolve the current ES contract.
3. Subscribe to the order book during active trading. Within 60 seconds require a snapshot followed by two book changes with advancing timestamps and at least two positive levels per side at pass time. Reject crossed books, off-tick prices and messages more than ten seconds from local time. Clear state on a reset. A timeout can reflect a quiet market, missing snapshot, clock skew or permissions.
4. Record the contract, level counts and result. Disconnect. Before replay integration, separately compare best quotes against an independent feed and test reconnects, gaps and snapshot recovery.

## Run from the repository root

Use Python 3.12 and keep the licensed RProtocolAPI 0.91.0.0 ZIP outside the repository. The probe compiles only the selected protobuf definitions in a temporary directory. It does not execute the sample programs. The login template version 5.55 and gateway follow SampleMD.py. Render authenticated with PromptCreative:Rook. The probe prefers 64-bit order sizes and accepts legacy sizes when the new fields are absent.

```sh
export RITHMIC_KIT="/path/to/RProtocolAPI (1).zip"
python -m venv .venv-l2
.venv-l2/bin/python -m pip install grpcio-tools==1.86.0 websockets==15.0.1
.venv-l2/bin/python -m unittest discover -s tests -p rithmic_l2_check.py
.venv-l2/bin/python tools/rithmic_l2.py
.venv-l2/bin/python tools/rithmic_l2.py --live
```

In Windows PowerShell set `$env:RITHMIC_KIT = "C:\path\to\RProtocolAPI (1).zip"` and use `.venv-l2\Scripts\python.exe` for the environment executable. Keep credentials out of command lines and source files. The live command prompts only after successful discovery with the kit certificate. The optional --public-proxy mode uses system trust for discovery only. It cannot be combined with --live.

## Render findings on December 14, 2026

**Authentication succeeded. Market data access failed with code 13, permission denied.** No usable ES or NQ data arrived. The tests establish the behavior of Rithmic Test for this account on this date. A separate trial login or system remains unconfirmed.

The development workspace proxy failed the kit certificate check. Temporary jobs based on the existing Render replay service in Virginia verified TLS directly. Times below are UTC. The job references identify runs in the Render dashboard.

| Start | Job | Observation |
|---|---|---|
| 12:30:25 | job-dcfu2lavcj2c73ef79jg | TLS 1.3, WebSocket upgrade and discovery passed. Response 17 listed Rithmic Test with code 0. |
| 12:36:43 | job-dcfu5mrl550s73ae8gc0 | Ticker login succeeded. ES front month lookup on CME returned response 114 code 13. |
| 12:38:06 | job-dcfu6bbl550s73aeaij0 | Direct CME order book subscriptions for ESH7 and ESZ6 returned response 101 code 13. |
| 12:40:47 | job-dcfu7ftg1s2s73bsjtvg | Ticker, repository and order plant logins succeeded. CME best bid and offer for ESH7 and NQH7 and depth for ESH7 returned code 13. |
| 12:42:05 | job-dcfu86lg1s2s73bsmmig | CME-Delayed ES front month and combined quotes plus depth for ESZ6, ESH7 and NQH7 returned code 13. Each symbol produced one NO_BOOK marker. No quotes or snapshots arrived in 42 seconds. |

The ES symbol search returned 45 rows, including ESH7 on CME-Delayed. Search visibility alone does not establish subscription rights. Exchange permissions (343) and exchange entitlements (3517) returned code 0 with zero exchange rows. The unsigned agreement query (501) returned code 7, no data. No orders were submitted and no agreements were accepted. Job completion alone does not indicate successful market access.

## Repeat the access checks

After the setup above, use a terminal or inject RITHMIC_USER and RITHMIC_PASSWORD privately and append `--from-env`. Never put values in a job command or logs.

```sh
.venv-l2/bin/python -m tools.rithmic_access --symbols ESZ6 ESH7 NQH7
```

Replace the historical contracts when they expire. This consolidated version of the temporary diagnostics checks quotes and depth separately for both exchanges. It logs response codes and counts, then unsubscribes on success. It queries the repository for unsigned agreements and the order plant only for permission and entitlement lists. It does not provision a job or change Render settings. Use the ticker-only `--live` probe above to verify actual depth once CME access is enabled.

Ask Rithmic which system carries the trial and whether it grants R|Protocol market data for CME or CME-Delayed. Include the response numbers, contracts and times above. Keep credentials, raw job payloads and licensed kit files private.
