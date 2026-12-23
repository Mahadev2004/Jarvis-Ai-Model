# Mark LVI GitHub Publisher Pack

Adds `plugins/github_publisher.py` without replacing the existing read/PR connector.

Install with Mark closed:

```powershell
& "%USERPROFILE%\Mark-LV\.venv-mark\Scripts\python.exe" install_pack.py --repo "%USERPROFILE%\Mark-LV" --apply
& "%USERPROFILE%\Mark-LV\.venv-mark\Scripts\python.exe" validate_pack.py --repo "%USERPROFILE%\Mark-LV"
```

Then restart Mark, enable `github_publisher`, and reconnect the model session.

See `GITHUB_PUBLISHER.md` for the intended workflow and limits.
