# Submission RC3: do not modify the frozen Makefile or experiment inputs.
include Makefile
.PHONY: submission-plan submission-tests submission-test-fast deployment-check eval-resume eval-baseline eval-candidate eval-own eval-own-baseline eval-own-candidate eval-review review-finalize eval-compare fault-test load release-smoke release-review release-check rollback-test report submission
SUBMISSION = python3 -m submission.cli
LOAD_PROFILE = $(if $(filter configs/default.yml,$(CONFIG)),auto,$(CONFIG))
CONCURRENCY ?= 4
RUN_ID ?=
LIVE = $(if $(filter yes,$(CONFIRM_LIVE)),--live)
PICK = $(if $(RUN_ID),--run-id $(RUN_ID))
submission-plan:
	$(SUBMISSION) plan
submission-test-fast:
	$(SUBMISSION) checks fast
submission-tests:
	$(SUBMISSION) checks regression
deployment-check:
	$(SUBMISSION) deployment
eval-resume eval-baseline:
	$(SUBMISSION) eval baseline eval $(PICK) $(LIVE)
eval-candidate:
	$(SUBMISSION) eval candidate eval $(PICK) $(LIVE)
eval-own-baseline:
	$(SUBMISSION) eval baseline own $(PICK) $(LIVE)
eval-own-candidate:
	$(SUBMISSION) eval candidate own $(PICK) $(LIVE)
eval-own:
	$(MAKE) eval-own-baseline CONFIRM_LIVE=$(CONFIRM_LIVE)
	$(MAKE) eval-own-candidate CONFIRM_LIVE=$(CONFIRM_LIVE)
eval-review:
	$(SUBMISSION) review prepare $(LIVE)
review-finalize:
	$(SUBMISSION) review finalize
eval-compare:
	$(SUBMISSION) compare
fault-test:
	$(SUBMISSION) checks faults
load:
	$(SUBMISSION) load --profile $(LOAD_PROFILE) --concurrency $(CONCURRENCY) $(LIVE)
release-smoke:
	$(SUBMISSION) release-smoke $(PICK) $(LIVE)
release-review:
	$(SUBMISSION) release-review $(LIVE) $(if $(filter yes,$(HUMAN)),--human)
rollback-test:
	$(SUBMISSION) rollback $(LIVE)
release-check:
	$(SUBMISSION) gate
report:
	$(SUBMISSION) report
submission:
	$(SUBMISSION) package
.PHONY: verify-evidence
verify-evidence:
	$(SUBMISSION) verify-evidence

.PHONY: audit-eval audit-release audit-all semantic-human import-evidence
audit-eval:
	$(SUBMISSION) audit
audit-release:
	$(SUBMISSION) audit --release
audit-all:
	$(SUBMISSION) audit --all
semantic-human:
	$(SUBMISSION) semantic-human --run-id $(RUN_ID)
import-evidence:
	$(SUBMISSION) import-evidence --source "$(SOURCE)"
