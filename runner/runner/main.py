"""Runner placeholder entrypoint.

The worker will pass an execution snapshot to this runner once the execution
engine is implemented. For now it only reports that the image is ready.
"""

import json


def main() -> int:
    print(json.dumps({"status": "placeholder", "message": "runner image is ready"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
