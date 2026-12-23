// The texts of Kinobu's apps, in the desktop's language over English. `part`: whose they are in files/i18n/*.json
import GLib from 'gi://GLib';

export function texts(extension, part) {
    const out = {};
    for (const language of ['en', GLib.get_language_names()[0].split(/[_.@]/)[0]]) {
        try {
            const [, bytes] = GLib.file_get_contents(`${extension.path}/../../../kinobu/current/files/i18n/${language}.json`);
            Object.assign(out, JSON.parse(new TextDecoder().decode(bytes))[part]);
        } catch {   // a language Kinobu does not speak
        }
    }
    return out;
}

// One of Kinobu's commands, and the one that opens its windows and tools
export const program = (extension, name) => `${extension.path}/../../../../bin/${name}`;
export const launcher = extension => program(extension, 'kinobu-launch');
