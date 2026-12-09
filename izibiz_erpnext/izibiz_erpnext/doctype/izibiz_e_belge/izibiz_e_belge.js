// Copyright (c) 2026, Framras AS and contributors
// For license information, please see license.txt

// Giden e-Fatura ve e-Arşiv kayıtları moved to trebelge's "TR GIB Giden e-Belge", named by their ETTN; this record is kept read-only.
frappe.ui.form.on("Izibiz E-Belge", {
	refresh(frm) {
		frm.disable_form();
		frm.set_intro(__("Giden e-Fatura ve e-Arşiv kayıtları artık TR GIB Giden e-Belge kayıtlarında; bu eski kayıt yalnız okunur."), "orange");
		const ettn = frm.doc.uuid || frm.doc.attempt_ettn;
		if (ettn) {
			frm.add_custom_button(__("TR GIB Giden e-Belge Kaydını Aç"), () =>
				frappe.set_route("Form", "TR GIB Giden e-Belge", ettn.toUpperCase())
			);
		}
	},
});
