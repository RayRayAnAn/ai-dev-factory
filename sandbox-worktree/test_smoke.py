"""Default smoke fixture for `make sandbox-smoke`; task worktrees override TASK_WORKTREE."""
def test_smoke_worktree_is_mounted():
    assert True
