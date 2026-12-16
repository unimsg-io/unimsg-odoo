declare module "models" {
    export interface UnimsgAccount {
        id: number;
        name: string;
    }
    export interface Composer {
        threadExpired: boolean;
    }
    export interface DiscussChannel {
        unimsg_account_id: UnimsgAccount;
        unimsg_channel_valid_until: import("luxon").DateTime;
        unimsg_partner_id: ResPartner;
        unimsg_platform: string | undefined;
        unimsg_window_enforced: boolean | undefined;
        unimsgMember: ChannelMember;
        unimsgPlatform: ReturnType<typeof import("@unimsg/core/common/platforms").getPlatform>;
        unimsgWindowActive: boolean;
        window_hours: number | undefined;
    }
    export interface Message {
        unimsgDegraded: boolean | undefined;
        unimsgForwarded: boolean | undefined;
        unimsgPlatformKey: string | false | undefined;
        unimsgStatus: string | undefined;
    }
    export interface MessagingMenu {
        unimsgTab: MessagingMenuTab;
    }
    export interface Thread {
        canSendUnimsg: boolean | undefined;
    }
}
declare module "menu_tabs" {
    export interface MenuTabs {
        UNIMSG: "unimsg";
    }
}
