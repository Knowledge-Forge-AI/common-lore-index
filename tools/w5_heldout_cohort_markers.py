"""Constants shared by the operational held-out caller and the generated/qualification paths.

A neutral module with no imports: the generated publication wrapper and the qualification owner read these values
here, so neither imports the operational caller. A unit test keeps ``NATIVE_QUALIFICATION_COHORT`` current.
"""

QUALIFICATION_HOME_MARKER = ".cloe-w5-heldout-qualification-home"
# Pinned so the operational path never imports the test-support fixture.
NATIVE_QUALIFICATION_COHORT = "sha256:c595795d861cf734c6e42659fa9ed37fdb0661548ec6c43ea18ad79a231d5238"
