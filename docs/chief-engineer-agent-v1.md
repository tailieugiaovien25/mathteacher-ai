# MathTeacher AI Chief Engineer Agent — V2

The V2 scheduled deployment defaults to the local Ollama provider at
`http://127.0.0.1:11434` with model `qwen3:0.6b`. The selected profile is made
authoritative for the Agent process, so an existing ADMIN runtime selection
cannot silently switch the scheduled run to another model. Ensure Ollama is
running and `ollama list` includes `qwen3:0.6b` before launching the Agent.

## Architecture

The Agent reuses the existing AI Kernel:
- SafeAgentPlanner and SafeAgentRuntime
- AutonomousOrchestrator
- system_admin.observer for read-only inspection
- system_admin.maintenance for the approval-gated source patch tool
- Persistent approval queue and run-history stores

## Read-only inspection

ADMIN can open **AI Agent** from the Streamlit sidebar to submit a bounded repository-inspection objective and review the run status and tool log. The page is available only in the ADMIN area, honors `SYSTEM_ADMIN_AI_ENABLED`, and does not expose test execution or source patching.

The observer allow-list contains:
- Git branch/worktree status and diff statistics.
- Bounded repository inventory; skips secret/configuration folders, virtual environments, caches, dependencies and local AI state.
- Reading selected Python, TOML, Markdown and YAML files inside the repository with size limits and credential scrubbing.
- The pytest tool is disabled by default because repository tests can have side effects. Enable it explicitly with `--allow-tests`; it can then run at most five selected `test_*.py` files beneath `src/tests/` using a fixed Python argument vector and timeout. Arbitrary shell commands are not accepted.

Run from the project root in Windows PowerShell:

    .\.venv\Scripts\Activate.ps1
    $env:PYTHONPATH = "$PWD\src"
    python -m ai_kernel.chief_engineer_agent --repo-root "$PWD" --objective "Kiểm tra trạng thái Git, kiểm kê mã nguồn và kiểm thử liên quan" --allow-tests

The Agent uses the AI provider/model configured for the existing AI Kernel. Do not paste API keys into command arguments, patch proposals, or reports.

## V2 source patch flow

V2 can apply a proposed patch only when all checks below pass:
1. The proposal targets 1–5 existing Python files under src/; creating, deleting, renaming, or modifying files outside src/ is not supported.
2. Every file includes its expected SHA-256. A changed source file invalidates the proposal.
3. New Python content must parse successfully and must not contain recognized credential patterns.
4. The proposal is stored under .mathteacher_ai/chief_engineer/patches/ and a pending approval is created. Preparing a patch does not change source files.
5. The ADMIN must inspect the unified diff, type the exact confirmation phrase, and provide a local ADMIN token.
6. Before writing source, the Agent creates a backup under .mathteacher_ai/chief_engineer/backups/<patch_id>/.
7. Writes use temporary files and atomic replacement. If a multi-file write fails, already-written files are restored from backup; the Agent records rollback state.

No source patch is automatically applied by the model planner. The V1 inspection tool allow-list remains read-only. The separate maintenance tool is MUTATING and requires the existing Kernel approval flow.

### Let the AI draft a proposal

The configured AI Kernel can draft a full-file replacement for up to three explicitly selected Python files under src/. The combined source sent to the model is limited to 24,000 characters; files containing recognized credential patterns are refused. The model response is checked against the exact path allow-list and revalidated by the deterministic patch validator.

Example:

    python -m ai_kernel.chief_engineer_agent --repo-root "$PWD" --draft-patch-for "src/portal_v2/ui/example.py" --rationale "Sửa lỗi kiểm tra dữ liệu đầu vào"

This command only creates a pending proposal, prints the generated diff, and reports patch_id/approval_id. It does not modify source files. Inspect the diff carefully before running the ADMIN approval command below.

### Prepare a proposal

Create a UTF-8 JSON file (keep local proposal files under .mathteacher_ai/ so Git ignores them) with this shape:

    {
      "rationale": "Lý do và phạm vi của bản vá",
      "changes": [
        {
          "path": "src/example/module.py",
          "expected_sha256": "64-character-lowercase-sha256-of-current-file",
          "content": "COMPLETE new Python file content"
        }
      ]
    }

Get the current SHA-256 in PowerShell:

    (Get-FileHash .\src\example\module.py -Algorithm SHA256).Hash.ToLowerInvariant()

Prepare the proposal:

    python -m ai_kernel.chief_engineer_agent --repo-root "$PWD" --prepare-patch-file ".mathteacher_ai\proposal.json"

Record the returned patch_id and approval_id. The command reports source_changed=false.

### Approve and apply

For the current PowerShell session, create a temporary random ADMIN token. Do not write it into the repository or share it in chat:

    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $env:MATH_TEACHER_AI_CHIEF_ENGINEER_ADMIN_TOKEN = ([BitConverter]::ToString($bytes) -replace '-', '').ToLowerInvariant()
    $rng.Dispose()

Then run:

    python -m ai_kernel.chief_engineer_agent --repo-root "$PWD" --approve-approval-id "<approval_id>" --admin-actor "local-admin"

The legacy flag `--approve-patch-id` remains available as an alias; both flags expect the **approval_id**, not the patch_id.

The CLI displays the unified diff before asking for the exact text:

    APPLY PATCH <approval_id>

It then prompts for the ADMIN token without echoing it. The token is not printed in Agent output. Clear the temporary environment variable when finished:

    Remove-Item Env:MATH_TEACHER_AI_CHIEF_ENGINEER_ADMIN_TOKEN

If the source SHA changed, the diff is stale, approval does not match, the token is wrong, or backup creation fails, source is not modified.

## Local state and limitations

Run history, approvals, patch proposals and backups live below:

    .mathteacher_ai/chief_engineer/

The entire .mathteacher_ai/ folder is ignored by Git. Backups are local to the machine and are not uploaded to GitHub automatically.

The Agent runs in the foreground when invoked directly from PowerShell. Optional Windows Task Scheduler scripts are provided below; registration is opt-in and is never performed automatically. The scheduled task runs read-only inspection without pytest and cannot invoke the patch-application CLI. The patch workflow has CI coverage on GitHub Actions but still requires a local Windows test before being used on production source files.


## Optional Windows Task Scheduler

The Agent remains a foreground process unless the owner explicitly registers a scheduled task. The provided scripts are opt-in and do not register or start anything by themselves.

After the feature branch has been safely checked out locally and the dependencies are ready, open PowerShell at the project root:

    .\scripts\chief_engineer\Register-ChiefEngineerTask.ps1 -RepoRoot "$PWD" -DailyAt "07:00"

To choose another installed model explicitly, pass `-Model` and (if needed)
`-OllamaBaseUrl`. The default is `qwen3:0.6b` on local Ollama. The generated
task configuration stores the provider/model/base URL, and the runner restores
the caller's environment after each run.

This registers a daily task under the current Windows account with the Limited run level. The first run occurs at the next scheduled time; registration does not launch the Agent immediately. The default objective is read-only Git status and repository inventory. The scheduled runner passes --no-tests, so the pytest tool is not even registered for scheduled runs. The scheduled task cannot invoke the V2 patch-application CLI.

Local run logs are written under:

    .mathteacher_ai\chief_engineer\logs\

To run the Agent once in the foreground:

    .\scripts\chief_engineer\Run-ChiefEngineer.ps1 -ConfigPath ".mathteacher_ai\chief_engineer\scheduled_task.json"

The runner requires the repository's .venv when available; it falls back to the Python executable on PATH. It sets PYTHONPATH to src and restores the caller's PYTHONPATH / PYTHONDONTWRITEBYTECODE values after execution.

For a one-time foreground run without registering any scheduled task:

    $env:PYTHONPATH = "$PWD\src"
    $env:MATH_TEACHER_AI_PROVIDER = "ollama"
    $env:MATH_TEACHER_AI_MODEL = "qwen3:0.6b"
    $env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
    $env:MATH_TEACHER_AI_RUNTIME_CONFIG_AUTHORITATIVE = "1"
    .\.venv\Scripts\python.exe -m ai_kernel.chief_engineer_agent --repo-root "$PWD" --objective "Kiểm tra Git và kiểm kê repository" --no-tests

To remove only the scheduled task without deleting state, backups or logs:

    .\scripts\chief_engineer\Unregister-ChiefEngineerTask.ps1

The scripts have a Windows PowerShell parser check in CI. Task registration and an actual scheduled execution still need to be verified on the user's Windows PC.


## Cài đặt thử nghiệm bằng Git worktree để giữ nguyên thư mục hiện tại

Không cần chuyển nhánh trong thư mục dự án đang có các thay đổi cá nhân. Có thể tạo worktree riêng và dùng lại Python virtual environment đã cài ở repository gốc.

Mở PowerShell:

    $OriginalRepo = "C:\Users\HH\Documents\mathteacher-ai-lesson-slide-designer"
    $Worktree = "C:\Users\HH\Documents\mathteacher-ai-chief-engineer-v2"

    if (Test-Path -LiteralPath $Worktree) {
        throw "Thư mục worktree đã tồn tại; chọn đường dẫn khác, không xóa thư mục cũ."
    }

    git -C $OriginalRepo status --short --branch
    git -C $OriginalRepo fetch origin "refs/heads/feature/chief-engineer-agent-v1:refs/remotes/origin/feature/chief-engineer-agent-v1"
    git -C $OriginalRepo worktree add -b feature/chief-engineer-agent-v2 $Worktree origin/feature/chief-engineer-agent-v1

Chạy thử foreground mà không sửa mã:

    $env:PYTHONPATH = "$Worktree\src"
    & "$OriginalRepo\.venv\Scripts\python.exe" -m ai_kernel.chief_engineer_agent --repo-root "$Worktree" --objective "Kiểm tra Git và kiểm kê cấu trúc repository" --no-tests

Nếu muốn đăng ký lịch chạy, tại worktree:

    .\scripts\chief_engineer\Register-ChiefEngineerTask.ps1 -RepoRoot "$PWD" -DailyAt "07:00" -PythonPath "$OriginalRepo\.venv\Scripts\python.exe"

Task Scheduler đăng nhập theo tài khoản Windows hiện tại (LogonType Interactive), do đó cần phiên người dùng đã đăng nhập. Với provider Ollama local, Ollama cũng phải hoạt động khi task đến giờ chạy. Lịch mặc định chỉ Git status và inventory; pytest bị loại khỏi Registry và không được thực thi.

Nếu cần gỡ worktree sau này, trước tiên dùng lệnh git worktree remove với đường dẫn worktree khi chắc chắn không còn thay đổi cần giữ. Không dùng lệnh xóa thư mục thủ công.
