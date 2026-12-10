# veda-features-api-cdk

This repo hosts both runtime and infrastructure for veda-features-api.

## Local Development

Run the docker-compose:

```shell
docker compose up --build
```

## Deployment

AWS CDK is used to deploy this API to AWS. The Node.js CDK CLI is pinned in
`package.json` and locked in `package-lock.json`.

Install the Python and Node.js dependencies, then use the Make targets:

```shell
make install-dev
make diff
make deploy ARGS="--profile <aws_profile>"
```

Use `make destroy` to remove the deployed stacks. The Makefile invokes the pinned
local CDK CLI through `node_modules/.bin/cdk`; no global CDK CLI is required.
