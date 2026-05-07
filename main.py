"""Application entrypoint for the multi-device automation runtime."""

import multiprocessing as mp

from config.user_settings import load_settings
from core.orchestrator import Orchestrator


def main() -> None:
    """Start the automation runtime."""
    orchestrator = Orchestrator(settings=load_settings())
    orchestrator.run()


if __name__ == "__main__":
    mp.freeze_support()
    main()
