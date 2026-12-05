# Read Me

Any `.zsh` files in this directory will be automatically sourced.

To add your own customized configuration directives, simply add new `.zsh` files to the `~/.zsh/config/` directory.

> Be sure to not edit any of the tracked files (listed below), otherwise you won't be able to use `git pull` to update.

The following is the list of files in the `~/.zsh/` directory which are tracked.

```none
.zsh/
└── config/
   ├── 01-config.zsh
   ├── 02-alias.zsh
   ├── 03-functions.zsh
   ├── 04-manpages.zsh
   └── README.md
```

## Branch review

`branchreview [base] [repo-path]` opens a snapshot of the current branch's
committed changes since its merge base with `base` (default: `main`) in a
separate VS Code window. The original checkout, including staged, unstaged,
and untracked work, stays available for normal edits and commits.

In Source Control, hover **Changes** and click **Open Changes** to review all
files in one diff editor. New files use Git's intent-to-add state so they appear
with the other unstaged changes. Review files are stored under
`~/worktrees/<repo>/branchreview.XXXXXX`; set `BRANCHREVIEW_WORKTREE_ROOT` to
choose a different root directory.

Start a review from the repository you are working in:

```sh
branchreview
```

Make fixes in the original checkout. The review is a snapshot and does not
refresh as you commit. Close the review window, finish the review, and start
another to see newer commits.

Remove the review worktree from the original checkout:

```sh
branchreview --done
```

Cleanup also works with an explicit repository path, or from the review
worktree. Only one review per repository can be open at a time. Cleanup refuses
review edits, unexpected staging changes, new commits, and extra files
(including ignored files). Copy out anything you need and restore the reviewed
snapshot before retrying. Reviews started by the older in-place implementation
can still be finished with `--done`.

Run the integration tests from the dotfiles repository root (requires Python 3,
Zsh, Git, and your configured Git author identity):

```sh
python3 .zsh/tests/test_branchreview.py
```
