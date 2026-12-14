"""Command-line entry point for agent requests."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from empath.agent.factory import build_input, create_agent
from empath.config import ConfigError, load_config


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Empath agent client")
    parser.add_argument("--config", type=Path, default=Path("configs/default.yml"))
    parser.add_argument("prompt", help="Message to send to the model")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        payload = build_input(config, args.prompt)
        agent = create_agent(config)
        result = agent.invoke(payload)
        response = result["messages"][-1]
        content = response.content
        if not isinstance(content, str):
            content = "\n".join(
                block if isinstance(block, str) else block.get("text", "")
                for block in content
                if isinstance(block, str) or block.get("type") == "text"
            )
        print(content)
        return 0
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
    except Exception:
        print("Agent request failed; check provider configuration.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
