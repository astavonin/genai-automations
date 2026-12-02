import sys
from agent_flow.backends.codex import cli

sys.modules[__name__] = cli
