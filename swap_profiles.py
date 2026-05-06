import os
import shutil

dir1 = os.path.expanduser("~/.codex")
dir2 = os.path.expanduser("~/.codex_cli")
tmp_dir = os.path.expanduser("~/.codex_swap_tmp")

items_to_swap = [
    "auth.json",
    "history.jsonl",
    "session_index.jsonl",
    "logs_2.sqlite",
    "logs_2.sqlite-shm",
    "logs_2.sqlite-wal",
    "state_5.sqlite",
    "state_5.sqlite-shm",
    "state_5.sqlite-wal",
    "sessions",
    "shell_snapshots"
]

os.makedirs(tmp_dir, exist_ok=True)

for item in items_to_swap:
    path1 = os.path.join(dir1, item)
    path2 = os.path.join(dir2, item)
    path_tmp = os.path.join(tmp_dir, item)
    
    # Move item from dir1 to tmp
    if os.path.exists(path1):
        shutil.move(path1, path_tmp)
        
    # Move item from dir2 to dir1
    if os.path.exists(path2):
        shutil.move(path2, path1)
        
    # Move item from tmp to dir2
    if os.path.exists(path_tmp):
        shutil.move(path_tmp, path2)

shutil.rmtree(tmp_dir)
print("Successfully swapped Codex profiles!")
