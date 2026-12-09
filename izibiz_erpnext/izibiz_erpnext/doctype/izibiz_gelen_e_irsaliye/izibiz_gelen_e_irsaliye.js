// Copyright (c) 2026, Framras AS and contributors
// For license information, please see license.txt

// Gelen e-İrsaliyeler moved to trebelge's "TR GIB Gelen e-Belge", named by their ETTN; this record is kept
// read-only.
frappe.ui.form.on("Izibiz Gelen E-Irsaliye", {
	refresh(frm) {
		frm.disable_form();
		frm.set_intro(__("Gelen e-İrsaliyeler artık TR GIB Gelen e-Belge kayıtlarında; bu eski kayıt yalnız okunur."), "orange");
		frm.add_custom_button(__("TR GIB Gelen e-Belge Kaydını Aç"), () =>
			frappe.set_route("Form", "TR GIB Gelen e-Belge", frm.doc.uuid)
		);
	},
});
