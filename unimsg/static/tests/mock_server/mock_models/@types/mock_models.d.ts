declare module "mock_models" {
    import { UnimsgComposer as UnimsgComposer2 } from "@unimsg/../tests/mock_server/mock_models/unimsg_composer";
    import { UnimsgMessage as UnimsgMessage2 } from "@unimsg/../tests/mock_server/mock_models/unimsg_message";
    import { UnimsgTemplate as UnimsgTemplate2 } from "@unimsg/../tests/mock_server/mock_models/unimsg_template";

    export interface UnimsgComposer extends UnimsgComposer2 { }
    export interface UnimsgMessage extends UnimsgMessage2 { }
    export interface UnimsgTemplate extends UnimsgTemplate2 {}

    export interface Models {
        "unimsg.composer": UnimsgComposer,
        "unimsg.message": UnimsgMessage,
        "unimsg.template": UnimsgTemplate,
    }
}
