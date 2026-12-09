// Copyright (c) 2026, Framras AS and contributors
// For license information, please see license.txt

// The old list: its records moved to trebelge's "TR GIB Gelen e-Belge" and it no longer updates. It is on no
// menu; an old bookmark lands here and is sent on to the current list.
frappe.listview_settings["Izibiz Gelen Irsaliye Yaniti"] = {
	onload(listview) {
		listview.page.set_indicator(__("Taşındı: TR GIB Gelen e-Belge"), "orange");
		listview.page.set_primary_action(__("Güncel Listeyi Aç: {0}", [__("Gelen İrsaliye Yanıtları")]), () =>
			frappe.set_route("List", "TR GIB Gelen e-Belge", { document_type: "İrsaliye Yanıtı" })
		);
	},
};
