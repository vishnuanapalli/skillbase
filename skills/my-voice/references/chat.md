# Ordinary Claude chats (files do not persist)

Read this when files do not persist between conversations: Claude on the web, desktop or phone, outside a coding agent. The sandbox there may show a home folder, but it is wiped when the conversation ends, so a profile saved to `~/.my-voice/` would be gone next time. The profile travels inside the skill itself instead.

Cannot tell which case this is? If `~/.my-voice/profile.md` already exists, files persist. If not, and your tools do not make it clear, ask the person once whether this is a chat app or an agent running on their own computer.

## Where the profile lives

`references/profile.md` inside this skill folder. If it exists, the person has a personal copy and setup is done.

## After setup, or after any accepted change

1. Copy this skill folder to a working directory, and write the profile to `references/profile.md` inside the copy.
2. Zip it so the folder `my-voice/` is at the top of the archive:

   ```
   python3 -m zipfile -c my-voice.zip my-voice/
   ```

3. Give the person the zip, and `my-voice-profile.md` on its own as a readable backup.
4. Tell them in two lines: upload the zip once in the app's skill settings, replacing the old one. Until they do, this conversation still has the profile, but new conversations will not.

If files cannot be created in this chat, give the full profile as one code block and ask them to keep it. Next time, they paste it in and you use it as the profile for that conversation.

## What changes in a chat

- **Samples** arrive by paste or attachment. Do not store them. Keep only the measured numbers and the few sentences that go into the profile.
- **Asking** works the same. Without a question tool, ask in one line: "Write this in your voice? (yes / no / always for emails)".
- **Checking** works the same when the sandbox runs Python. If it cannot, check each rules line by hand, then reread the draft against each Habits line for this kind and `references/stock-phrases.md`, the anyone test included.
- **Learning from edits** produces a new zip each time a change is accepted. Batch changes: offer the new zip once at the end of the conversation, not after every edit.

## Privacy

A personal copy contains the person's profile. It is for their account only. If they ask how to share the skill with someone else, point them to the clean copy without `references/profile.md`.
