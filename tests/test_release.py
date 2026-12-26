"""The release script's changelog parsing, and that CHANGELOG.md has a usable newest entry."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import release  # noqa: E402


class Release(unittest.TestCase):
	def test_entries_newest_first_with_their_notes(self):
		text = ('# Changelog\n\nIntro.\n\n## [0.2.0] - 2027-01-02\n\n- Two.\n\n'
		        '## [0.1.0] - 2026-11-15\n\n### Added\n- One.\n')
		self.assertEqual(release.changelog_entries(text),
		                 [('0.2.0', '- Two.'), ('0.1.0', '### Added\n- One.')])
		self.assertEqual(release.changelog_entries('# Changelog\n'), [])

	def test_resumes_only_an_unreleased_tag_on_this_commit(self):
		def can_resume(tags='v1.0.0', tagged='abc', released=False):
			answers = {'tag': tags, 'rev-list': tagged, 'rev-parse': 'abc'}
			with mock.patch.object(release, 'git', lambda *a: answers[a[0]]), \
			     mock.patch.object(release.shutil, 'which', return_value='gh'), \
			     mock.patch.object(release.subprocess, 'run', return_value=mock.Mock(returncode=0 if released else 1)):
				return release.can_resume('v1.0.0')
		self.assertTrue(can_resume())
		self.assertFalse(can_resume(tags=''))
		self.assertFalse(can_resume(tagged='def'))
		self.assertFalse(can_resume(released=True))

	def test_changelog_has_a_newest_entry(self):
		with open(os.path.join(ROOT, 'CHANGELOG.md'), encoding='utf-8') as f:
			entries = release.changelog_entries(f.read())
		self.assertTrue(entries and entries[0][1], 'CHANGELOG.md needs a "## [x.y.z]" entry with notes')


if __name__ == '__main__':
	unittest.main()
