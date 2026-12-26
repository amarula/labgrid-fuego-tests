# Minimal makefile for Sphinx documentation
#

# You can set these variables from the command line, and also
# from the environment for the first two.
SPHINXOPTS  ?=
SPHINXBUILD ?= sphinx-build

SOURCEDIR  = docs/source
CONFIGDIR  = docs/source
BUILDDIR   = build/docs

.PHONY: help html clean

help:
	@echo "Please use 'make <target>' where <target> is one of: html, clean"
	@echo "Example: make html"

html:
	@$(SPHINXBUILD) -M html "$(SOURCEDIR)" "$(BUILDDIR)" -c "$(CONFIGDIR)" $(SPHINXOPTS) $(O)

# Catch-all to prevent "No rule to make target" errors for the build type
%:
	@:

clean:
	rm -rf build/
