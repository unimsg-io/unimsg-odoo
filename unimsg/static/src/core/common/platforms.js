/**
 * Static platform table; mirrors data/unimsg_platform_data.xml.
 * `svg` is the full brand artwork (static/img/platforms); `small` is a flat
 * glyph tuned for 12-24px (static/img/platforms/small), used in the chatter, the
 * thread lists and forms. Platforms without a `small` file use `svg` for both.
 * `icon` is a FontAwesome fallback for unknown platforms.
 */
const IMG = "unimsg/static/img/platforms";
export const PLATFORMS = {
    whatsapp: { label: "WhatsApp", svg: `${IMG}/whatsapp.svg`, small: `${IMG}/small/whatsapp.svg`, maxAttachments: 1, window: true, reactions: true },
    telegram: { label: "Telegram", svg: `${IMG}/telegram.svg`, small: `${IMG}/small/telegram.svg`, maxAttachments: 1, window: false, reactions: true },
    instagram: { label: "Instagram", svg: `${IMG}/instagram.svg`, small: `${IMG}/small/instagram.svg`, maxAttachments: 1, window: false, reactions: true },
    bale: { label: "Bale", svg: `${IMG}/bale.svg`, maxAttachments: 1, window: false, reactions: true },
    rubika: { label: "Rubika", svg: `${IMG}/rubika.svg`, maxAttachments: 1, window: false, reactions: true },
    eitaa: { label: "Eitaa", svg: `${IMG}/eitaa.svg`, maxAttachments: 1, window: false, reactions: false },
    webchat: { label: "Live chat", svg: `${IMG}/livechat.svg`, maxAttachments: 1, window: false, reactions: false },
};

const FALLBACK = {
    label: "Unimsg",
    svg: "unimsg/static/img/logo/unimsg.svg",
    icon: "o-unimsg-logoIcon",
    color: "",
    maxAttachments: 1,
    window: false,
    reactions: false,
};

/**
 * @param {string|false|undefined} key
 * @returns {typeof FALLBACK & {key: string, svg?: string, small?: string, src: string, smallSrc: string}}
 */
export function getPlatform(key) {
    const platform = PLATFORMS[key] || FALLBACK;
    const src = platform.svg ? `/${platform.svg}` : "";
    const smallSrc = platform.small ? `/${platform.small}` : src;
    return { key: key || "", ...platform, src, smallSrc };
}
