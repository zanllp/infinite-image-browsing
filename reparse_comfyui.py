"""Parse the ComfyUI images of an existing IIB library again, in place.

IIB keeps the metadata of an image in its database from the moment it is indexed. After
an update that changes how ComfyUI images are parsed (see docs/comfyui-graph-walk.md),
the images indexed earlier keep the old values until they are parsed again. This script
does that without losing custom tags and likes: the image rows stay, only the automatic
tags (model, sampler, LoRA, prompt, ...) and the stored metadata are renewed. Entries
whose metadata you edited by hand in IIB are left alone.

Usage (stop IIB first; run from IIB's root folder, the one with app.py):

    python reparse_comfyui.py                # dry run: only counts, changes nothing
    python reparse_comfyui.py --limit 20     # dry run for the first 20 images
    python reparse_comfyui.py --force        # back up the database, then re-parse
    python reparse_comfyui.py --force --limit 20    # try it on 20 images first

The database is the one IIB uses: --db_path, else the environment variable IIB_DB_PATH,
else iib.db in the current folder. With --force a copy is written next to it first
(iib.db.bak-<date>). The script can be interrupted and started again.
"""
import argparse
import os
import sqlite3
import sys
import time
from contextlib import closing
from datetime import datetime

COMFYUI_WHERE = "exif_edited = 0 AND exif LIKE '%Source Identifier: ComfyUI%'"


def backup_database(db_file: str) -> str:
    """Copy the database with SQLite's own backup, which is safe while the file is in use."""
    target = f"{db_file}.bak-{datetime.now():%Y%m%d-%H%M%S}"
    with closing(sqlite3.connect(db_file)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
    return target


def select_paths(db_file: str, limit):
    with closing(sqlite3.connect(db_file)) as conn:
        sql = f"SELECT path FROM image WHERE {COMFYUI_WHERE} ORDER BY id"
        params = ()
        if limit:
            sql += " LIMIT ?"
            params = (limit,)
        return [row[0] for row in conn.execute(sql, params)]


def renew_tag_counts(conn) -> None:
    """The re-parse does not count a tag down that no image has any more (an old sampler
    name, say): count the automatic tags again and drop those left without an image.
    Custom tags are not touched."""
    conn.execute(
        "UPDATE tag SET count = (SELECT COUNT(*) FROM image_tag WHERE image_tag.tag_id = tag.id) "
        "WHERE type <> 'custom'"
    )
    conn.execute(
        "DELETE FROM tag WHERE type <> 'custom' "
        "AND NOT EXISTS (SELECT 1 FROM image_tag WHERE image_tag.tag_id = tag.id)"
    )
    conn.commit()


def setup_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Parse the ComfyUI images of an existing IIB library again, in place. "
        "Custom tags and likes stay. Without --force it only counts."
    )
    parser.add_argument(
        "--db_path",
        type=str,
        default=os.getenv("IIB_DB_PATH", "iib.db"),
        help="Path to the IIB database. Default: IIB_DB_PATH, else 'iib.db'.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Actually re-parse. Without this flag it is a dry run that changes nothing.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Only the first N ComfyUI images, to try it out.",
    )
    return parser


def main() -> int:
    args = setup_parser().parse_args()
    db_file = os.path.abspath(args.db_path)
    if not os.path.isfile(db_file):
        print(f"Database not found: {db_file}\nGive its path with --db_path.", file=sys.stderr)
        return 1

    paths = select_paths(db_file, args.limit)
    present = [p for p in paths if os.path.isfile(p)]
    print(f"Database: {db_file}")
    print(f"ComfyUI images in the database: {len(paths)}, of which the file exists: {len(present)}")
    if len(paths) - len(present):
        print(
            f"{len(paths) - len(present)} files are missing (moved, deleted, or the folder is "
            "not mounted here); they are skipped. In a container, run the script inside it."
        )
    if not present:
        print("Nothing to do.")
        return 0
    if not args.force:
        print("Dry run: nothing changed. Stop IIB, then run again with --force.")
        return 0

    # Imported here so that --help and the dry run work without IIB's packages.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from scripts.iib.db.datamodel import DataBase
    from scripts.iib.db.update_image_data import add_image_data_single

    print(f"Backup: {backup_database(db_file)}")
    DataBase.path = db_file
    conn = DataBase.get_conn()
    started = time.time()
    for i, path in enumerate(present, 1):
        # An empty date makes IIB's incremental indexer treat the file as changed: it
        # parses the image again, removes its automatic tags and restores the date.
        conn.execute("UPDATE image SET date = '' WHERE path = ?", (path,))
        conn.commit()
        add_image_data_single(path)
        if i % 500 == 0 or i == len(present):
            print(f"  {i} / {len(present)}  ({time.time() - started:.0f} s)")
    renew_tag_counts(DataBase.get_conn())

    left = DataBase.get_conn().execute("SELECT COUNT(*) FROM image WHERE date = ''").fetchone()[0]
    print(f"Done: {len(present)} images parsed again.")
    if left:
        print(f"{left} could not be parsed (see the log); IIB tries them again at its next scan.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
