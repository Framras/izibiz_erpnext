// Copyright (c) 2026, Framras AS and contributors
// For license information, please see license.txt

// The old list: its records moved to trebelge's "TR GIB Giden e-Belge" and it no longer updates. It is on no
// menu; an old bookmark lands here and is sent on to the current list.
frappe.listview_settings["Izibiz E-Belge"] = {
	onload(listview) {
		listview.page.set_indicator(__("Taşındı: TR GIB Giden e-Belge"), "orange");
		listview.page.set_primary_action(__("Güncel Listeyi Aç: {0}", [__("Giden e-Fatura / e-Arşiv")]), () =>
			frappe.set_route("List", "TR GIB Giden e-Belge", { document_type: ["!=", "e-İrsaliye"] })
		);
	},
};
