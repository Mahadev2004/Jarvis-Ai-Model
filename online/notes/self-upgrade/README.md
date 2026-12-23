# Developer test sources

These are the exact focused test sources used for this build. They are included
for inspection and future development; they are not installed into live Mark.
They were run in the Linux development checkout, not in the extracted ZIP or on
the user's Windows machine.

To reproduce the suite in a disposable compatible Mark checkout:

1. Put the three payload files at their normal plugin/tools paths.
2. Copy `install_pack.py` to `tools/install_self_upgrade.py` and
   `validate_pack.py` to `tools/validate_self_upgrade.py` in that checkout.
3. Copy these test files to its `tests` directory.
4. Run `python -m unittest discover -s tests -p 'test_self_upgrade*.py'` there.

The plugin tests use the real `core.outcome` and `core.plugin_loader` modules
from that compatible checkout. Model calls, processes, and UI interactions are
mocked. Tests are not a runtime sandbox, and the native Windows demonstration
in README.md remains a separate acceptance step.
