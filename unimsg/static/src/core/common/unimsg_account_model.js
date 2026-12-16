import { Record } from "@mail/model/export";

/** The channel account of a Unimsg conversation (only its name is sent to the store). */
export class UnimsgAccount extends Record {
    static _name = "unimsg.account";

    /** @type {number} */
    id;
    /** @type {string} */
    name;
}

UnimsgAccount.register();
