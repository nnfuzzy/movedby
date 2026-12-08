"""The release runs the tests before it builds, so it needs what CI installs for them.

The rehearsal of 0.2.0 stopped here: the windows' tests could not load Qt on the release's
machine, because only CI installed the system libraries Qt links against.
"""

from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def installs(name: str) -> list[str]:
    """The lines of a workflow that install system packages."""
    return [line.strip() for line in (WORKFLOWS / name).read_text().splitlines() if "apt-get install" in line]


def test_the_release_installs_the_system_packages_ci_installs_for_the_tests():
    ci = installs("ci.yml")
    assert ci, "ci.yml installs no system package: this test holds nothing"
    assert installs("release.yml") == ci
