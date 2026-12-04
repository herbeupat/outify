const apiBase = document.body.dataset.apiBase;
const playlistsEl = document.getElementById('playlists');
const trackSectionEl = document.getElementById('track-section');
const connectionStatusEl = document.getElementById('connection-status');
const loginViewEl = document.getElementById('login-view');
const disconnectBtnEl = document.getElementById('disconnect-btn');
let lastAutoCheckedYear = null;

function authHeader(username, password) {
  return 'Basic ' + btoa(`${username}:${password}`);
}

function applyYearPlaylistSelection(newYear) {
  if (lastAutoCheckedYear && lastAutoCheckedYear !== newYear) {
    const previousCheckbox = document.querySelector(`.playlist-checkbox[value="${CSS.escape(lastAutoCheckedYear)}"]`);
    if (previousCheckbox) previousCheckbox.checked = false;
  }
  const newCheckbox = document.querySelector(`.playlist-checkbox[value="${CSS.escape(newYear)}"]`);
  if (newCheckbox) newCheckbox.checked = true;
  lastAutoCheckedYear = newYear;
}

async function connect() {
  const username = document.getElementById('username').value;
  const password = document.getElementById('password').value;

  if (!username || !password) {
    connectionStatusEl.textContent = 'Fill in username and password, then connect.';
    return;
  }

  const btn = document.getElementById('connect-btn');
  btn.disabled = true;
  trackSectionEl.style.display = 'none';
  connectionStatusEl.textContent = 'Connecting…';

  try {
    const response = await fetch(`${apiBase}/playlists`, {
      headers: { 'Authorization': authHeader(username, password) },
    });
    if (!response.ok) {
      connectionStatusEl.textContent = 'Could not connect (check credentials).';
      return;
    }
    const names = await response.json();
    playlistsEl.innerHTML = '';
    if (names.length === 0) {
      playlistsEl.innerHTML = '<span class="hint">No playlists found.</span>';
    } else {
      for (const name of names) {
        const label = document.createElement('label');
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.className = 'playlist-checkbox';
        checkbox.value = name;
        label.appendChild(checkbox);
        label.appendChild(document.createTextNode(' ' + name));
        playlistsEl.appendChild(label);
      }
    }
    lastAutoCheckedYear = null;
    connectionStatusEl.textContent = '';
    loginViewEl.style.display = 'none';
    disconnectBtnEl.style.display = '';
    trackSectionEl.style.display = '';
    const switchModeBtn = document.getElementById('switch-mode-btn');
    document.getElementById('switch-mode-label').textContent = 'Album';
    document.getElementById('switch-mode-icon').src = `${apiBase}/icons/album.png`;
    switchModeBtn.setAttribute('aria-label', 'Switch to album download');
    switchModeBtn.style.display = '';
    document.querySelector('.toolbar').style.display = '';
    document.getElementById('shared-playlist-options').style.display = '';
    document.getElementById('album-form').style.display = 'none';
    document.body.classList.add('connected');
  } catch (err) {
    connectionStatusEl.textContent = 'Could not connect: ' + err.message;
  } finally {
    btn.disabled = false;
  }
}

document.getElementById('connect-btn').addEventListener('click', connect);

document.getElementById('switch-mode-btn').addEventListener('click', () => {
  const albumFormEl = document.getElementById('album-form');
  const showingAlbumForm = albumFormEl.style.display !== 'none';
  trackSectionEl.style.display = showingAlbumForm ? '' : 'none';
  albumFormEl.style.display = showingAlbumForm ? 'none' : '';
  const switchBtn = document.getElementById('switch-mode-btn');
  document.getElementById('switch-mode-label').textContent = showingAlbumForm ? 'Album' : 'Track';
  document.getElementById('switch-mode-icon').src = `${apiBase}/icons/${showingAlbumForm ? 'album' : 'track'}.png`;
  switchBtn.setAttribute('aria-label', showingAlbumForm ? 'Switch to album download' : 'Switch to track download');
});

disconnectBtnEl.addEventListener('click', () => {
  document.getElementById('password').value = '';
  playlistsEl.innerHTML = '';
  lastAutoCheckedYear = null;
  document.body.classList.remove('connected');
  disconnectBtnEl.style.display = 'none';
  trackSectionEl.style.display = 'none';
  document.getElementById('switch-mode-btn').style.display = 'none';
  document.querySelector('.toolbar').style.display = 'none';
  document.getElementById('shared-playlist-options').style.display = 'none';
  document.getElementById('album-form').style.display = 'none';
  loginViewEl.style.display = '';
  connectionStatusEl.textContent = 'Fill in username and password, then connect.';
  document.getElementById('password').focus();
});

for (const id of ['username', 'password']) {
  const input = document.getElementById(id);
  // Changing the credentials invalidates the current session: hide the form until reconnected.
  input.addEventListener('input', () => {
    trackSectionEl.style.display = 'none';
    document.getElementById('switch-mode-btn').style.display = 'none';
  document.querySelector('.toolbar').style.display = 'none';
    document.getElementById('shared-playlist-options').style.display = 'none';
    document.getElementById('album-form').style.display = 'none';
    connectionStatusEl.textContent = 'Fill in username and password, then connect.';
  });
  // Enter would otherwise submit the form while the track fields are still hidden.
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      connect();
    }
  });
}

document.getElementById('fetch-metadata-btn').addEventListener('click', async () => {
  const username = document.getElementById('username').value;
  const password = document.getElementById('password').value;
  const url = document.getElementById('url').value;

  if (!username || !password) {
    alert('Please fill in username and password first.');
    return;
  }
  if (!url) {
    alert('Please fill in the URL first.');
    return;
  }

  const btn = document.getElementById('fetch-metadata-btn');
  const originalContent = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span>';

  try {
    const response = await fetch(`${apiBase}/track/metadata?url=${encodeURIComponent(url)}`, {
      headers: { 'Authorization': authHeader(username, password) },
    });
    const data = await response.json();

    if (!response.ok) {
      alert('Could not fetch metadata: ' + (data.error || response.statusText));
      return;
    }

    if (data.title) document.getElementById('title').value = data.title;
    if (data.album && data.album.name) document.getElementById('album').value = data.album.name;
    if (Array.isArray(data.artists) && data.artists.length > 0) {
      document.getElementById('artist').value = data.artists.map(a => a.name).join(', ');
    }
    if (data.year) {
      document.getElementById('year').value = data.year;
      applyYearPlaylistSelection(data.year);
    }
    if (Array.isArray(data.thumbnail) && data.thumbnail.length > 0) {
      document.getElementById('cover').value = data.thumbnail[data.thumbnail.length - 1].url;
    }
  } catch (err) {
    alert('Could not fetch metadata: ' + err.message);
  } finally {
    btn.disabled = false;
    btn.innerHTML = originalContent;
  }
});

document.getElementById('new-track-btn').addEventListener('click', () => {
  for (const id of ['artist', 'album', 'title', 'url', 'year', 'track', 'cover', 'new_playlist']) {
    document.getElementById(id).value = '';
  }
  const resultEl = document.getElementById('result');
  resultEl.style.display = 'none';
  resultEl.textContent = '';
  resultEl.className = '';
  window.scrollTo({ top: 0, behavior: 'smooth' });
});

document.getElementById('new-album-btn').addEventListener('click', () => {
  for (const id of ['album-url', 'album-artist', 'album-name']) {
    document.getElementById(id).value = '';
  }
  const resultEl = document.getElementById('album-result');
  resultEl.style.display = 'none';
  resultEl.textContent = '';
  resultEl.className = '';
  window.scrollTo({ top: 0, behavior: 'smooth' });
});

document.getElementById('album-form').addEventListener('submit', async (e) => {
  e.preventDefault();

  const username = document.getElementById('username').value;
  const password = document.getElementById('password').value;
  const payload = {
    url: document.getElementById('album-url').value,
    artist: document.getElementById('album-artist').value.trim(),
    album: document.getElementById('album-name').value.trim(),
    auto_add_to_year_playlist: document.getElementById('auto-add-year-playlist').checked,
    stream: true,
    add_to_playlist: Array.from(document.querySelectorAll('.playlist-checkbox:checked')).map(cb => cb.value),
  };
  const newPlaylist = document.getElementById('new_playlist').value.trim();
  if (newPlaylist) payload.add_to_playlist.push(newPlaylist);

  const btn = document.getElementById('download-album-btn');
  const albumResultEl = document.getElementById('album-result');
  btn.disabled = true;
  albumResultEl.style.display = 'block';
  albumResultEl.className = '';
  albumResultEl.textContent = 'Downloading album… This may take a while.';

  try {
    const response = await fetch(`${apiBase}/album`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': authHeader(username, password),
      },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const data = await response.json();
      throw new Error(data.error || response.statusText);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let total = 0;
    let completed = 0;
    const trackStatuses = [];

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop();

      for (const line of lines) {
        if (!line.trim()) continue;
        const event = JSON.parse(line);
        if (event.type === 'start') {
          total = event.total;
          albumResultEl.className = '';
          albumResultEl.textContent = `Downloading ${event.album} — 0/${total} tracks\n`;
        } else if (event.type === 'progress') {
          completed = event.completed;
          const statusLabel = {
            existing: 'already existed',
            downloaded: 'downloaded',
            failed: 'failed',
          }[event.status] || event.status;
          const label = `${event.track}. ${event.title}: ${statusLabel}`;
          trackStatuses.push(label);
          albumResultEl.textContent = `Progress: ${completed}/${total} tracks\n\n${trackStatuses.join('\n')}`;
        } else if (event.type === 'complete') {
          albumResultEl.className = event.failed.length ? 'error' : 'success';
          albumResultEl.textContent = `Completed: ${event.downloaded.length} downloaded, ${event.existing.length} already existed, ${event.failed.length} failed (${total} total)\n\n${trackStatuses.join('\n')}`;
          if (event.failed.length) {
            albumResultEl.textContent += `\n\nFailed: ${event.failed.map(track => `${track.track}. ${track.title}`).join(', ')}`;
          }
        }
      }
    }
    if (buffer.trim()) {
      const event = JSON.parse(buffer);
      if (event.type === 'complete') {
        albumResultEl.className = event.failed.length ? 'error' : 'success';
        albumResultEl.textContent = `Completed: ${event.downloaded.length} downloaded, ${event.existing.length} already existed, ${event.failed.length} failed (${total} total)\n\n${trackStatuses.join('\n')}`;
        if (event.failed.length) {
          albumResultEl.textContent += `\n\nFailed: ${event.failed.map(track => `${track.track}. ${track.title}`).join(', ')}`;
        }
      }
    }
  } catch (err) {
    albumResultEl.className = 'error';
    albumResultEl.textContent = 'Request failed: ' + err.message;
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('track-form').addEventListener('submit', async (e) => {
  e.preventDefault();

  const username = document.getElementById('username').value;
  const password = document.getElementById('password').value;

  const payload = {
    artist: document.getElementById('artist').value,
    album: document.getElementById('album').value,
    title: document.getElementById('title').value,
    url: document.getElementById('url').value,
  };

  const year = document.getElementById('year').value;
  if (year) payload.year = year;

  const track = document.getElementById('track').value;
  if (track) payload.track = parseInt(track, 10);

  const cover = document.getElementById('cover').value;
  if (cover) payload.cover = cover;

  payload.auto_add_to_year_playlist = document.getElementById('auto-add-year-playlist').checked;
  const selectedPlaylists = Array.from(document.querySelectorAll('.playlist-checkbox:checked')).map(cb => cb.value);
  const newPlaylist = document.getElementById('new_playlist').value.trim();
  if (newPlaylist) selectedPlaylists.push(newPlaylist);
  if (selectedPlaylists.length > 0) payload.add_to_playlist = selectedPlaylists;

  const resultEl = document.getElementById('result');
  resultEl.style.display = 'block';
  resultEl.className = '';
  resultEl.textContent = 'Downloading…';

  try {
    const response = await fetch(`${apiBase}/track`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': authHeader(username, password),
      },
      body: JSON.stringify(payload),
    });

    const data = await response.json();
    resultEl.className = response.ok ? 'success' : 'error';
    resultEl.textContent = JSON.stringify(data, null, 2);
    alert(response.ok ? 'Download complete: ' + data.file_path : 'Download failed: ' + data.error);
  } catch (err) {
    resultEl.className = 'error';
    resultEl.textContent = 'Request failed: ' + err.message;
    alert('Download failed: ' + err.message);
  }
});
