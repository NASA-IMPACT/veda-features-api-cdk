.PHONY: install-dev install install-node lint synth diff deploy destroy

CDK := uv run node_modules/.bin/cdk

install-dev:
	uv sync --all-groups --locked

install:
	uv sync --no-dev --locked

install-node: package-lock.json
	npm ci

lint:
	uv run pre-commit run --all-files

STACKS = --all

synth: install-node
	$(CDK) synth -v

diff: install-node
	$(CDK) diff $(STACKS) -v

deploy: install-node
	$(CDK) deploy $(STACKS) $(ARGS)

destroy: install-node
	$(CDK) destroy $(STACKS)
