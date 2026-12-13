# Server setup — Volcano pilot leg on Alibaba Cloud

Target host: `root@115.29.229.178` (Ubuntu 26.04.1 LTS, Python 3.14.4).
Working directory: **`/root/exp`** — nothing outside it is touched.

The host also runs the owner's `llm-gateway` (service `llm-gateway`, port 5100).
This experiment does **not** go through it, does not use port 5100, and must not
stop, restart, or edit that service, its code, its config or its database.

## 0. Prerequisites (checked, not installed)

`git`, `python3` (3.14.4, `venv` importable) and `tmux` were already present;
nothing was reinstalled and the system Python was not touched.

If a fresh host lacks them (Ubuntu):

```bash
apt-get update && apt-get install -y git python3 tmux python3-venv
```

## 1. Package the workspace locally

Excluding the virtual env, caches, the offline test output, both pilot run
directories (they hold this machine's own records) and anything key-like:

```bash
cd /e/jyy/llm-authority-study
tar -czf /tmp/pilot_pkg_20261212.tar.gz \
  --exclude='./.venv' --exclude='./.g7-venv' --exclude='*/__pycache__' --exclude='*.pyc' \
  --exclude='./supplementary_2026/pilot/offline' \
  --exclude='./supplementary_2026/pilot/runs' \
  --exclude='./supplementary_2026/pilot/run' \
  --exclude='./.git/index.lock' --exclude='*.exp_keys' --exclude='./.env' .
```

## 2. Copy and verify

```bash
ssh aliyun 'mkdir -p /root/exp'
scp /tmp/pilot_pkg_20261212.tar.gz aliyun:/root/exp/
ssh aliyun 'cd /root/exp && tar -xzf pilot_pkg.tar.gz && rm -f pilot_pkg.tar.gz'
ssh aliyun 'sha256sum /root/exp/supplementary_2026/pilot/jobs.jsonl'
```

The hash must equal the one recorded in `pilot_design.json`
(`42e2878b…bda2a8` at packaging time). A mismatch means the wrong tree was sent.

## 3. Virtual environment (own, not the gateway's)

```bash
ssh aliyun 'cd /root/exp && python3 -m venv .venv_exp'
ssh aliyun 'cd /root/exp && ./.venv_exp/bin/pip install -q \
  -i https://mirrors.aliyun.com/pypi/simple/ -r supplementary_2026/pilot/requirements.txt'
ssh aliyun 'cd /root/exp && ./.venv_exp/bin/python -c "import httpx,json_repair,pydantic;print(\"ok\")"'
```

## 4. Volcano key — one key, mode 600, never on screen

Written over ssh stdin from the local User-scope variable, so the value never
appears in a command line, a log or a shell history:

```powershell
$k = [Environment]::GetEnvironmentVariable('ARK_AGENT_PLAN_API_KEY','User')
"export ARK_AGENT_PLAN_API_KEY='$k'" | ssh aliyun "umask 077; cat > /root/exp/.exp_keys"
```

`printf` must end the line with `\n` only. A CRLF line ending puts a `\r` into the
header value and httpx rejects it with `LocalProtocolError: Illegal header value`,
which also prints the key. Check, and strip if needed:

```bash
ssh aliyun "grep -c \$'\r' /root/exp/.exp_keys"   # must be 0
ssh aliyun "sed -i 's/\r$//' /root/exp/.exp_keys"
```

## 5. Endpoint check before any call

```bash
ssh aliyun "cd /root/exp && bash run_volcano.sh --check-only"
```

`run_volcano.sh` prints the base URL and the resolved address, and refuses to run
if the host resolves to `115.29.229.178`, `localhost` or `127.0.0.1`. Expected
host: `ark.cn-beijing.volces.com` (official Ark endpoint, IPv4 `118.196.65.58`).
The script passes `--proxy ""` so `httpx` connects directly with no proxy.

## 6. Run under tmux

```bash
ssh aliyun "cd /root/exp && tmux new-session -d -s pilot-volcano \
  'bash /root/exp/run_volcano.sh > /root/exp/run.log 2>&1'"
ssh aliyun "tmux ls; tail -12 /root/exp/run.log"
```

Records land in `/root/exp/supplementary_2026/pilot/runs/volcano/`
(`responses.jsonl` and `http_attempts.jsonl`, both append-only, each record
carrying `channel="volcano"` and `host`). Progress:

```bash
ssh aliyun "wc -l /root/exp/supplementary_2026/pilot/runs/volcano/responses.jsonl"
```

A transport failure that survives the two permitted resubmissions stops the run
and writes `transport_abort.json` beside the records; nothing beyond that is
retried and the remaining jobs are left for a later run.

## 7. Detach and confirm the gateway is untouched

```bash
ssh aliyun "systemctl is-active llm-gateway"
```

Expected: `active`, both before and after the run.

## 8. Bring the results back

```bash
scp -r aliyun:/root/exp/supplementary_2026/pilot/runs/volcano \
  /e/jyy/llm-authority-study/supplementary_2026/pilot/runs/
cd /e/jyy/llm-authority-study/supplementary_2026/pilot
python merge_runs.py            # -> pilot/responses.jsonl + responses_merge.json
python pilot_score.py           # replay scoring on the merged file
```

`merge_runs.py` verifies nothing is invented: it records each shard's sha256 and
record count, keeps the last record per `job_id`, and fills the six derived
columns (`finish_reason`, `content_text`, `tool_calls`, `usage_input`,
`usage_output`, `usage_reasoning`) from the stored raw body when they are null —
which is the case for Volcano records written before the provider branch in
`normalise()` was fixed.

If a rerun is needed after a partial run, the same command resumes: completed
`job_id`s are skipped, so no request is paid for twice.
