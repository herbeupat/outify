import os
import threading
from time import sleep

from utils import *

class Playlist:

    def __init__(self, dir: str, name: str, append: bool):
        self.dir = dir
        if name.endswith(".m3u"):
            self.name = name
        else:
            self.name = name + ".m3u"
        self.list = []
        self.waiting_tasks = []
        self.thread = None
        self.print_thread_update_status = False
        self.append = append
        self._existing_songs = self.read_existing_songs() if append else set()


    def format_file_name(self, file_name: str):
        if file_name.startswith(self.dir + '/'):
            return file_name[len(self.dir) + 1:]
        return file_name


    def song_key(self, file_name: str):
        return os.path.normcase(os.path.normpath(self.format_file_name(file_name)))


    def read_existing_songs(self):
        playlist_path = os.path.join(self.dir, self.name)
        if not os.path.isfile(playlist_path):
            return set()
        with open(playlist_path, encoding='utf-8') as playlist_file:
            return {
                self.song_key(line.strip())
                for line in playlist_file
                if line.strip() and not line.startswith('#')
            }


    def add_song(self, path):
        formatted_path = self.format_file_name(path)
        song_key = self.song_key(formatted_path)
        if song_key not in self._existing_songs and all(self.song_key(song) != song_key for song in self.list if song != 'WAITING_TASK'):
            self.list.append(formatted_path)
            self._existing_songs.add(song_key)


    def add_waiting_song(self, task):
        self.waiting_tasks.append(
            {
                'task': task,
                'pos': len(self.list)
            }
        )
        self.list.append("WAITING_TASK")
        if not self.thread:
            self.thread = threading.Thread(target=self.process_waiting_tasks)
            self.thread.start()

    def process_waiting_tasks(self):
        while len(self.waiting_tasks) > 0:
            if self.print_thread_update_status:
                print(f"Processing waiting tasks, {len(self.waiting_tasks)} items left")
            item = self.waiting_tasks.pop(0)
            task = item['task']
            pos = item['pos']
            task_result = task()
            if task_result:
                formatted_path = self.format_file_name(task_result)
                song_key = self.song_key(formatted_path)
                if song_key in self._existing_songs:
                    self.list[pos] = ''
                elif any(
                    self.song_key(song) == song_key
                    for index, song in enumerate(self.list)
                    if index != pos and song != 'WAITING_TASK'
                ):
                    self.list[pos] = ''
                else:
                    self.list[pos] = formatted_path
                    self._existing_songs.add(song_key)
        self.thread = None
        if self.print_thread_update_status:
            print(f"Processing waiting tasks ended")


    def write_to_disk(self):
        self.print_thread_update_status = True
        if self.thread and self.thread.is_alive():
            print(f"\nWaiting for download thread to finish ({len(self.waiting_tasks) + 1} items left)")
        while self.thread and self.thread.is_alive():
            sleep(5)
        if len(self.list) == 0:
            print(f"{WARNING} Empty list, won't be saved{ENDC}")
            return
        playlist_path = self.dir + os.sep + self.name
        print("\nSaving playlist to " + playlist_path)
        if self.append and os.path.isfile(playlist_path):
            playlist_file = open(playlist_path, 'a')
        else:
            playlist_file = open(playlist_path, 'w')
            playlist_file.write('#EXTM3U\n')
        for item in self.list:
            if item == 'WAITING_TASK':
                print(f"{WARNING} invalid item {item} won't be saved{ENDC}")
                continue
            if not item:
                continue
            playlist_file.write(item)
            playlist_file.write("\n")
        playlist_file.close()

