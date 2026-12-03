"""
敲敲救 · 救护员审核状态修改工具

为什么需要这个：
    `rescuer_profile.verify_status` 决定救护员能否被调度。
    `find_candidates()` 只筛选 `verify_status == 'approved'`，
    而注册时该字段固定为 `pending`，当前代码里**没有任何接口能改它**。
    不改的话，派单候选永远是空的。

用法：
    双击 approve_rescuer.bat
    或： .venv/Scripts/python.exe approve_rescuer.py
"""

import sqlite3
import sys

DB = "instance/dev.db"


def main() -> int:
    conn = sqlite3.connect(DB)
    rows = conn.execute(
        "SELECT rp.id, rp.user_id, u.phone, u.name, rp.verify_status "
        "FROM rescuer_profile rp JOIN user u ON u.id = rp.user_id"
    ).fetchall()

    if not rows:
        print("当前没有救护员档案。")
        print("请先注册一个 role=rescuer 的账号（Apifox 里注册，或用 register 接口）。")
        conn.close()
        return 1

    print("当前救护员列表：")
    for profile_id, user_id, phone, name, status in rows:
        print(f"  档案id={profile_id}  用户id={user_id}  手机={phone}  姓名={name}  状态={status}")

    conn.execute("UPDATE rescuer_profile SET verify_status = 'approved'")
    conn.commit()
    print()
    print("已将全部救护员设为 approved（审核通过，可被调度）。")
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
