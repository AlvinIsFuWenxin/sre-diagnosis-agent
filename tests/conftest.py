import os

# A developer's local .env may switch recording on; tests must never write to the real log.
os.environ["SRE_AGENT_LOG_INTERACTIONS"] = "false"
