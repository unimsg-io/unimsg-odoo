import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { useRef } from "@web/owl2/utils";
import { TextField, textField } from "@web/views/fields/text/text_field";
import { Tooltip } from "@web/core/tooltip/tooltip";
import { usePopover } from "@web/core/popover/popover_hook";


import { PLATFORMS } from "@unimsg/core/common/platforms";

// Template variables ({{n}}) are limited to 10 on every platform for now.
export const MAX_VARIABLES = Math.max(10, ...Object.values(PLATFORMS).map((p) => p.maxVariables || 0));

export class UnimsgVariablesTextField extends TextField {
    static template = "unimsg.UnimsgVariablesTextField";
    static components = { ...TextField.components };
    setup() {
        super.setup();
        this.textareaRef = useRef("textarea");
        this.variablesButton = useRef("variablesButton");
        this.popover = usePopover(Tooltip, { animation: false, position: "left" });
    }

    _onClickAddVariables() {
        const originalContent = this.textareaRef.el.value;
        const start = this.textareaRef.el.selectionStart;
        const end = this.textareaRef.el.selectionEnd;

        const matches = Array.from(originalContent.matchAll(/{{(\d+)}}/g));
        const integerList = matches.map((match) => parseInt(match[1]));
        const nextVariable = Math.max(...integerList, 0) + 1;

        if (nextVariable > MAX_VARIABLES) {
            this.popover.open(this.variablesButton.el, {
                tooltip: _t("You can set a maximum of %s variables.", MAX_VARIABLES),
            });
            browser.setTimeout(this.popover.close, 2600);
            return;
        }

        const separator = originalContent.slice(0, start) ? " " : "";
        this.textareaRef.el.value =
            originalContent.slice(0, start) +
            separator +
            "{{" +
            nextVariable +
            "}}" +
            originalContent.slice(end, originalContent.length);
        // Trigger onInput from input_field hook to set field as dirty
        this.textareaRef.el.dispatchEvent(new InputEvent("input"));
        // Keydown on "enter" commits the changes and triggers onchange for some fields
        this.textareaRef.el.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
        this.textareaRef.el.focus();
        const newCursorPos = start + separator.length + nextVariable.toString().length + 4; // 4 = "{{" + "}}"
        this.textareaRef.el.setSelectionRange(newCursorPos, newCursorPos);
    }
}

export const unimsgVariablesTextField = {
    ...textField,
    component: UnimsgVariablesTextField,
    additionalClasses: [...(textField.additionalClasses || []), "o_field_text"],
};

registry.category("fields").add("unimsg_text_variables", unimsgVariablesTextField);
