.PHONY: run test test-ui doctor install
run:      ## start the dashboard in the foreground
	python3 server.py
test:     ## backend tests (no extra dependencies)
	python3 -m unittest -v test_server test_agents test_hub_mcp test_workflow
test-ui:  ## browser tests (needs: pip install playwright, and Chrome)
	python3 -m unittest -v test_ui test_chat_ui test_rich
doctor:   ## verify installed agent CLIs (Copilot, Antigravity, Claude Code, Codex)
	python3 agent_worker.py --doctor
install:  ## install systemd user service
	./install.sh
