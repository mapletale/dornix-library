"""Writes down when you read which book: a line in log.csv every time a book is closed."""

import csv
import os
import time

NAME = "Reading log"
VERSION = "1.0"


def setup(api):
    started = {}

    def opened(book):
        started[book["id"]] = time.time(), book["percent"]

    def closed(book):
        if book["id"] not in started:
            return
        begin, percent = started.pop(book["id"])
        with open(os.path.join(api.data_folder, "log.csv"), "a", encoding="utf-8", newline="") as f:
            csv.writer(f).writerow([time.strftime("%Y-%m-%d %H:%M", time.localtime(begin)),
                                    round((time.time() - begin) / 60), "%.1f" % percent, "%.1f" % book["percent"],
                                    book["title"]])

    def where(chosen):
        api.ui.message("Reading log", os.path.join(api.data_folder, "log.csv"))

    api.on("opened", opened)
    api.on("closed", closed)
    api.add_command("Where the reading log is", where)
