// The texts of Kinobu's apps, over English: in the first of the person's languages that Kinobu speaks. `part`: whose they are in files/i18n/*.json
import GLib from 'gi://GLib';

const read = (extension, language) => JSON.parse(new TextDecoder().decode(
    GLib.file_get_contents(`${extension.path}/../../../kinobu/current/files/i18n/${language}.json`)[1]));

export function texts(extension, part) {
    for (const name of [...GLib.get_language_names(), 'en']) {
        try {
            return {...read(extension, 'en')[part], ...read(extension, name.split(/[_.@]/)[0])[part]};
        } catch {   // a language Kinobu does not speak
        }
    }
    return {};
}

// One of Kinobu's commands, and the one that opens its windows and tools
export const program = (extension, name) => `${extension.path}/../../../../bin/${name}`;
export const launcher = extension => program(extension, 'kinobu-launch');
