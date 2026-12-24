#!/usr/bin/env python3
"""Runs every n-th test of one test file, so that a slow file can run in parts side by side.

  python3 -I -B scripts/run_part.py <part> <parts> <test file> [the test file's own arguments]

Parts 1 to n together hold every test exactly once, new ones included: they are dealt out by position.
"""
import importlib.util
import sys
import unittest

part, parts, path = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
sys.argv = sys.argv[3:]
spec = importlib.util.spec_from_file_location("part_of_tests", path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


def flat(suite):
    for t in suite:
        yield from flat(t) if isinstance(t, unittest.TestSuite) else (t,)


tests = list(flat(unittest.defaultTestLoader.loadTestsFromModule(module)))
result = unittest.TextTestRunner().run(unittest.TestSuite(tests[part - 1::parts]))
sys.exit(not result.wasSuccessful() or not tests)
