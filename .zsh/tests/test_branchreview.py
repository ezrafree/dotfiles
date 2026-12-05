import os
from pathlib import Path
import subprocess
import tempfile
import unittest


FUNCTIONS = Path(__file__).resolve().parents[1] / 'config/03-functions.zsh'
SOURCE = FUNCTIONS.read_text()
SCRIPT = 'has() { (( $+commands[$1] )); }\n' + SOURCE[SOURCE.index('\nbranchreview() {'):]
SCRIPT += '\nbranchreview "$@"\n'


class BranchReviewTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.repo = self.root / 'source repo'
        self.repo.mkdir()
        self.env = os.environ.copy()
        for name in list(self.env):
            if name.startswith('GIT_'):
                del self.env[name]
        self.env['BRANCHREVIEW_WORKTREE_ROOT'] = str(self.root / 'worktrees')
        self.env['CODE_LOG'] = str(self.root / 'code.log')
        bin_dir = self.root / 'bin'
        bin_dir.mkdir()
        code = bin_dir / 'code'
        code.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$CODE_LOG"\nexit "${CODE_EXIT:-0}"\n')
        code.chmod(0o755)
        self.env['PATH'] = str(bin_dir) + os.pathsep + self.env['PATH']
        self.git('init', '-q', '-b', 'main')
        for name in ['modified', 'deleted', 'renamed']:
            (self.repo / name).write_text('original\n')
        (self.repo / '.gitignore').write_text('ignored\n')
        self.commit('initial')
        self.base = self.git('rev-parse', 'HEAD')
        self.git('switch', '-qc', 'feature')
        (self.repo / 'modified').write_text('committed\n')
        (self.repo / 'deleted').unlink()
        (self.repo / 'renamed').rename(self.repo / 'new name')
        (self.repo / 'added').write_text('new\n')
        (self.repo / 'empty').touch()
        (self.repo / 'binary').write_bytes(b'\x00\x01\x02')
        self.commit('feature')
        self.head = self.git('rev-parse', 'HEAD')

    def git(self, *args, repo=None):
        return subprocess.check_output(
            ['git', '-C', str(repo or self.repo), *args], env=self.env, text=True
        ).strip()

    def commit(self, message, repo=None):
        self.git('add', '-A', repo=repo)
        self.git('-c', 'commit.gpgsign=false', 'commit', '-qm', message, repo=repo)

    def review(self, *args, succeeds=True, repo=None):
        result = subprocess.run(
            ['zsh', '-f', '-c', SCRIPT, 'branchreview', *map(str, args)],
            cwd=repo or self.repo, env=self.env, capture_output=True, text=True
        )
        if succeeds:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def start(self):
        self.review()
        args = Path(self.env['CODE_LOG']).read_text().splitlines()
        self.assertEqual(args[0], '--new-window')
        return Path(args[1])

    def test_committed_diff_is_unstaged_and_original_stays_usable(self):
        (self.repo / 'modified').write_text('staged\n')
        self.git('add', 'modified')
        (self.repo / 'modified').write_text('unstaged\n')
        (self.repo / 'untracked').write_text('local\n')
        before = self.git('status', '--porcelain=v1')
        review = self.start()
        self.assertNotEqual(review, self.repo)
        self.assertEqual(self.git('symbolic-ref', '--short', 'HEAD'), 'feature')
        self.assertEqual(self.git('status', '--porcelain=v1'), before)
        self.assertEqual(self.git('diff', '--cached', repo=review), '')
        self.assertEqual(self.git('ls-files', '--others', repo=review), '')
        expected = self.git('diff', '--binary', self.base, self.head)
        self.assertEqual(self.git('diff', '--binary', repo=review), expected)
        self.commit('keep working')
        current = self.git('rev-parse', 'HEAD')
        self.review('--done')
        self.assertFalse(review.exists())
        self.assertEqual(self.git('rev-parse', 'HEAD'), current)
        self.assertEqual(self.git('worktree', 'list', '--porcelain').count('worktree '), 1)

    def test_cleanup_preserves_edits_and_can_be_retried(self):
        review = self.start()
        (review / 'modified').write_text('review edit\n')
        self.review('--done', succeeds=False)
        self.assertEqual((review / 'modified').read_text(), 'review edit\n')
        (review / 'modified').write_text('committed\n')
        self.review('--done', repo=review)
        self.assertFalse(review.exists())

    def test_cleanup_preserves_untracked_and_ignored_files(self):
        review = self.start()
        for name in ['notes', 'ignored']:
            with self.subTest(name=name):
                (review / name).write_text('keep\n')
                self.review('--done', succeeds=False)
                self.assertTrue((review / name).exists())
                (review / name).unlink()
        self.review('--done')

    def test_cleanup_preserves_review_commits(self):
        review = self.start()
        self.commit('review commit', repo=review)
        self.review('--done', succeeds=False)
        self.assertTrue(review.exists())

    def test_duplicate_review_does_not_create_another_worktree(self):
        review = self.start()
        self.review(succeeds=False)
        self.assertEqual(self.git('worktree', 'list', '--porcelain').count('worktree '), 2)
        self.review('-d')
        self.assertFalse(review.exists())

    def test_editor_failure_is_reported_and_review_can_be_cleaned(self):
        self.env['CODE_EXIT'] = '1'
        self.review(succeeds=False)
        review = Path(Path(self.env['CODE_LOG']).read_text().splitlines()[-1])
        self.assertTrue(review.exists())
        self.review('--done')
        self.assertFalse(review.exists())

    def test_cleanup_preserves_staged_only_edits(self):
        review = self.start()
        (review / 'modified').write_text('staged review edit\n')
        self.git('add', 'modified', repo=review)
        (review / 'modified').write_text('committed\n')
        self.review('--done', succeeds=False)
        self.assertEqual(self.git('show', ':modified', repo=review), 'staged review edit')

    def test_legacy_review_can_still_be_finished(self):
        state = self.repo / '.git/branchreview'
        state.write_text('feature\n' + self.head + '\n')
        self.git('switch', '--quiet', '--detach')
        self.git('reset', '--quiet', '--soft', self.base)
        self.review('--done')
        self.assertEqual(self.git('symbolic-ref', '--short', 'HEAD'), 'feature')
        self.assertEqual(self.git('status', '--porcelain=v1'), '')
        self.assertFalse(state.exists())

    def test_invalid_base_and_empty_review_leave_no_worktree(self):
        self.review('missing-base', succeeds=False)
        self.review('feature', succeeds=False)
        self.assertEqual(self.git('worktree', 'list', '--porcelain').count('worktree '), 1)
        self.assertFalse((self.repo / '.git/branchreview').exists())

    def test_corrupt_state_cannot_remove_original_checkout(self):
        review = self.start()
        state = self.repo / '.git/branchreview/state'
        fields = state.read_text().splitlines()
        fields[0] = str(self.repo)
        state.write_text('\n'.join(fields) + '\n')
        self.review('--done', succeeds=False)
        self.assertTrue(review.exists())
        self.assertEqual(self.git('rev-parse', 'HEAD'), self.head)

    def test_source_can_be_a_linked_worktree(self):
        linked = self.root / 'linked'
        self.git('worktree', 'add', '-qb', 'linked', str(linked), self.head)
        self.review('main', linked)
        review = Path(Path(self.env['CODE_LOG']).read_text().splitlines()[-1])
        self.assertEqual(self.git('symbolic-ref', '--short', 'HEAD', repo=linked), 'linked')
        self.review('--done', linked)
        self.assertFalse(review.exists())


if __name__ == '__main__':
    unittest.main()
