TERRAFORM ?= terraform
export TERRAFORM

.PHONY: check fmt test structure

## check: fmt -check, init -backend=false, validate and test for every module and region root, plus structure tests
check:
	bash scripts/check.sh

## fmt: rewrite files with terraform fmt
fmt:
	$(TERRAFORM) fmt -recursive .

## test: terraform test for every module and region root
test:
	@for d in modules/*/ envs/*/*/; do echo "== $$d"; $(TERRAFORM) -chdir=$$d init -backend=false -input=false >/dev/null && $(TERRAFORM) -chdir=$$d test || exit 1; done

## structure: repository layout tests
structure:
	python3 -m unittest discover -s tests -v
