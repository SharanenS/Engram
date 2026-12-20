"""Phase 09 runtime: GitHub sync is model-free unless explicitly overridden."""

import sys

from run_phase02 import main

if __name__ == "__main__":
    if "--allow-ai" in sys.argv:
        sys.argv.remove("--allow-ai")
    elif "--no-ai" not in sys.argv:
        sys.argv.append("--no-ai")
    main()
