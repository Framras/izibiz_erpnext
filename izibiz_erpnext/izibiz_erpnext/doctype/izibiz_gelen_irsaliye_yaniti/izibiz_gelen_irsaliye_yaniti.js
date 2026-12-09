// Copyright (c) 2026, Framras AS and contributors
// For license information, please see license.txt

// Gelen irsaliye yanıtları moved to trebelge's "TR GIB Gelen e-Belge", named by their ETTN; this record is kept
// read-only.
frappe.ui.form.on("Izibiz Gelen Irsaliye Yaniti", {
	refresh(frm) {
		frm.disable_form();
		frm.set_intro(__("Gelen irsaliye yanıtları artık TR GIB Gelen e-Belge kayıtlarında; bu eski kayıt yalnız okunur."), "orange");
		frm.add_custom_button(__("TR GIB Gelen e-Belge Kaydını Aç"), () =>
			frappe.set_route("Form", "TR GIB Gelen e-Belge", frm.doc.uuid)
		);
	},
});
