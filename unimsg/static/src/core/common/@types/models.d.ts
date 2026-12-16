declare module "models" {
    export interface Message {
        unimsgStatus: string,
        unimsgDegraded: boolean,
        unimsgPlatformKey: string|false,
        unimsgForwarded: boolean,
    }
    export interface Thread {
        unimsg_channel_valid_until: string,
        unimsg_platform: string,
        unimsg_account_id: number,
        unimsg_window_enforced: boolean,
        unimsgPlatform: import("@unimsg/core/common/platforms").PlatformInfo,
        unimsgChannelValidUntilDatetime: import("luxon").DateTime|undefined,
        unimsgWindowActive: boolean,
        canSendUnimsg: boolean,
    }
    export interface Composer {
        threadExpired: boolean,
    }
}
