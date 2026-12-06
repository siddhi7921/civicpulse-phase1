"""Smoke tests for the one-command foundation pipeline."""

import sys

import pipeline


def test_python_version_is_supported() -> None:
    assert sys.version_info >= (3, 11)


def test_pipeline_completes() -> None:
    assert pipeline.main() == 0
