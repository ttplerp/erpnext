// Role Permissions Manager: type-to-search, plus Reports and Pages.
//
// Loaded after Frappe's own page script through the `page_js` hook in hooks.py.
//
// 1. Search boxes. The page's two plain dropdowns only match on the first
//    letters of a name. They are hidden and replaced by search boxes that match
//    anywhere ("coordinator" finds "Office Coordinator Assignment"). The hidden
//    dropdowns still hold the chosen DocType and Role, so Frappe's own
//    permission table code (get_doctype, get_role, render) is unchanged.
//
// 2. Reports and Pages. Frappe's page only handles DocTypes. The first box also
//    lists every report and page; picking one shows which roles can open it,
//    with Add Role / Remove / Reset. Routes:
//      permission-manager/Report/<report name>
//      permission-manager/Page/<page name>
//    (permission-manager/Report on its own is still the "Report" DocType.)
//    With only a Role picked, the reports and pages it can open are listed
//    under its DocType permissions.
//    Server side: erpnext/utilities/permission_manager.py.
//
// The panel uses buttons, not checkboxes: Frappe's page saves every checkbox
// clicked inside it as a DocType permission (add_check_events).

(() => {
	const Engine = frappe.PermissionEngine;
	if (!Engine || Engine.prototype.__has_search) return;
	Engine.prototype.__has_search = true;

	const API = "erpnext.utilities.permission_manager.";
	const SCREEN_TYPES = ["Report", "Page"];
	const original = {
		make: Engine.prototype.make,
		setup_page: Engine.prototype.setup_page,
		refresh: Engine.prototype.refresh,
		render: Engine.prototype.render,
	};

	Engine.prototype.make = function () {
		// fetch reports and pages alongside Frappe's DocType and Role lists
		this.screens_loaded = frappe
			.xcall(API + "get_screens")
			.catch(() => ({ reports: [], pages: [] }));
		original.make.call(this);
	};

	Engine.prototype.setup_page = function () {
		original.setup_page.call(this);
		this.doctype_select.closest(".frappe-control").hide();
		this.role_select.closest(".frappe-control").hide();

		this.screens_loaded.then((screens) => {
			this.doctype_search = add_search(this, {
				fieldname: "perm_doctype_search",
				placeholder: __("Search Document Type, Report or Page..."),
				options: doctype_and_screen_options(this.options.doctypes, screens),
				width_class: "col-md-4",
				on_pick: (value) => go_to(this, value),
			});
			this.role_search = add_search(this, {
				fieldname: "perm_role_search",
				placeholder: __("Search Role..."),
				options: this.options.roles,
				width_class: "col-md-3",
				on_pick: (value) => pick_role(this, value),
			});
			show_current_selection(this);
		});
	};

	// Replaces Frappe's version so a report/page route never selects the
	// "Report" or "Page" DocType by mistake.
	Engine.prototype.set_from_route = function () {
		if (!this.doctype_select) {
			// selects not yet loaded, call again after a bit
			setTimeout(() => this.set_from_route(), 500);
			return;
		}

		const route = frappe.get_route();
		this.screen =
			SCREEN_TYPES.includes(route[1]) && route[2]
				? { screen_type: route[1], name: route[2] }
				: null;

		if (this.screen) {
			this.doctype_select.prop("selectedIndex", 0);
		} else if (route[1]) {
			this.doctype_select.val(route[1]);
		} else if (frappe.route_options) {
			if (frappe.route_options.doctype) {
				this.doctype_select.val(frappe.route_options.doctype);
			}
			if (frappe.route_options.role) {
				this.role_select.val(frappe.route_options.role);
			}
			frappe.route_options = null;
		} else {
			this.doctype_select.prop("selectedIndex", 0);
		}

		this.refresh();
		show_current_selection(this);
	};

	Engine.prototype.refresh = function () {
		// lets late server replies see that the user has moved on
		this.view_id = (this.view_id || 0) + 1;

		if (this.screen && this.doctype_select) {
			this.page.clear_secondary_action();
			this.page.clear_primary_action();
			load_screen(this);
			return;
		}
		return original.refresh.call(this);
	};

	Engine.prototype.render = function (perm_list) {
		// a DocType reply that arrives after the user picked a report/page
		if (this.screen) return;

		original.render.call(this, perm_list);
		const role = this.get_role();
		if (role && !this.get_doctype()) {
			show_role_screens(this, role);
		}
	};

	// ---- search boxes ----

	function add_search(engine, { fieldname, placeholder, options, width_class, on_pick }) {
		const control = engine.page.add_field({
			fieldname,
			label: placeholder,
			placeholder,
			fieldtype: "Autocomplete",
			options,
			// show every match; the dropdown scrolls
			max_items: options.length,
			change() {
				// Autocomplete clears text that matches no option, so "" means
				// "nothing selected", like the dropdown's first entry.
				on_pick(this.value || "");
			},
		});
		control.$wrapper.removeClass("col-md-2").addClass(width_class);

		// clicking into a filled box selects its text, so typing replaces it
		control.$input.on("focus", function () {
			setTimeout(() => this.select(), 0);
		});

		return control;
	}

	function doctype_and_screen_options(doctypes, screens) {
		const options = [
			...doctypes,
			...screens.reports.map((r) => ({
				label: `${__(r.name)} (${__("Report")})`,
				value: screen_value("Report", r.name),
			})),
			...screens.pages.map((p) => ({
				label: `${__(p.title || p.name)} (${__("Page")})`,
				value: screen_value("Page", p.name),
			})),
		];

		// The box maps typed text back to a value by label, so labels must be
		// unique. Report names can equal DocType names (e.g. "Journal Entry");
		// the "(Report)" suffix covers that, and repeated page titles get their
		// page name added.
		const seen = {};
		options.forEach((o) => (seen[o.label] = (seen[o.label] || 0) + 1));
		options.forEach((o) => {
			if (seen[o.label] > 1 && parse_screen_value(o.value)) {
				o.label = `${o.label} – ${parse_screen_value(o.value).name}`;
			}
		});

		return options.sort((a, b) => a.label.localeCompare(b.label));
	}

	function screen_value(screen_type, name) {
		return `${screen_type}::${name}`;
	}

	function parse_screen_value(value) {
		const [screen_type, ...rest] = (value || "").split("::");
		return SCREEN_TYPES.includes(screen_type) && rest.length
			? { screen_type, name: rest.join("::") }
			: null;
	}

	function go_to(engine, value) {
		const screen = parse_screen_value(value);
		const route = screen ? [screen.screen_type, screen.name] : [value];
		const current = frappe.get_route().slice(1).filter(Boolean);
		if (route.filter(Boolean).join("/") === current.join("/")) return;
		frappe.set_route("permission-manager", ...route);
	}

	function pick_role(engine, value) {
		const $select = engine.role_select;
		const current = $select.prop("selectedIndex") > 0 ? $select.val() : "";
		if (value === current) return;

		if (value) {
			$select.val(value);
		} else {
			$select.prop("selectedIndex", 0);
		}
		$select.trigger("change");
	}

	function show_current_selection(engine) {
		// set_input only redraws the box; it does not fire change
		engine.doctype_search?.set_input(
			engine.screen
				? screen_value(engine.screen.screen_type, engine.screen.name)
				: engine.get_doctype() || ""
		);
		engine.role_search?.set_input(engine.get_role() || "");
	}

	// ---- report / page panel ----

	function load_screen(engine) {
		const view_id = engine.view_id;
		engine.set_empty_message(__("Loading"));
		frappe
			.xcall(API + "get_screen_roles", engine.screen)
			.then((data) => {
				if (view_id === engine.view_id) render_screen(engine, data);
			})
			.catch(() => {
				if (view_id === engine.view_id) {
					engine.set_empty_message(__("Could not load this report or page."));
				}
			});
	}

	function render_screen(engine, data) {
		const esc = frappe.utils.escape_html;
		const type_label = __(data.screen_type);
		const standard = new Set(data.standard_roles);
		const is_page = data.screen_type === "Page";

		engine.page.clear_secondary_action();
		engine.page.set_primary_action(__("Add Role"), () => add_role(engine, data), "add");
		if (data.changed) {
			engine.page.set_secondary_action(__("Reset to Standard Roles"), () =>
				reset_roles(engine, data)
			);
		}

		engine.body.empty();
		const $intro = $(`<div class="mb-4"></div>`).appendTo(engine.body);
		$intro.append(
			`<p>${__("{0} {1}: users with any of these roles can open it.", [
				type_label,
				`<b>${esc(data.name)}</b>`,
			])}</p>`
		);
		if (data.ref_doctype) {
			$intro.append(
				`<p class="text-muted small">${__(
					"They also need Report permission on {0}.",
					[
						`<a href="/app/permission-manager/${encodeURIComponent(
							data.ref_doctype
						)}">${esc(__(data.ref_doctype))}</a>`,
					]
				)}</p>`
			);
		}

		if (!data.roles.length) {
			$intro.append(
				`<p class="text-warning">${__(
					"No roles are set, so every user can open this {0}.",
					[type_label.toLowerCase()]
				)}</p>`
			);
			return;
		}

		const $table = $(`<div class="table-responsive">
			<table class="table table-borderless">
				<thead><tr>
					<th style="width: 300px">${__("Role")}</th>
					<th>${__("Source")}</th>
					<th style="width: 100px"></th>
				</tr></thead>
				<tbody></tbody>
			</table>
		</div>`).appendTo(engine.body);

		data.roles.forEach((role) => {
			const $row = $("<tr>").appendTo($table.find("tbody"));
			// role name opens the list of users with that role (Frappe's helper)
			engine.set_show_users($("<td>").appendTo($row), role);

			const source = standard.has(role)
				? __("Set on the {0} itself", [type_label.toLowerCase()])
				: __("Added here");
			$(`<td class="text-muted">${source}</td>`).appendTo($row);

			const $remove = $(
				`<button class="btn btn-xs btn-default">${__("Remove")}</button>`
			).appendTo($("<td>").appendTo($row));

			if (is_page && standard.has(role)) {
				// Frappe always lets a page's own roles in (Page.is_permitted)
				lock($remove, __("A page's own roles can't be removed here."));
			} else if (data.roles.length === 1) {
				lock($remove, __("Keep at least one role, or every user could open it."));
			} else {
				$remove.on("click", () => remove_role(engine, data, role));
			}
		});

		$(`<p class="text-muted small">${
			data.changed
				? __("Changed here. The {0}'s own roles are: {1}.", [
						type_label.toLowerCase(),
						data.standard_roles.map((r) => esc(__(r))).join(", ") || __("none"),
				  ])
				: __("These are the roles set on the {0} itself.", [type_label.toLowerCase()])
		}</p>`).appendTo(engine.body);
	}

	function lock($button, reason) {
		$button.prop("disabled", true).attr("title", reason);
	}

	function add_role(engine, data) {
		const taken = new Set(data.roles);
		const options = engine.options.roles.filter((r) => !taken.has(r.value));
		const picked = engine.get_role();

		const dialog = new frappe.ui.Dialog({
			title: __("Add Role to {0}", [data.name]),
			fields: [
				{
					fieldtype: "Autocomplete",
					fieldname: "role",
					label: __("Role"),
					options,
					reqd: 1,
					default: picked && !taken.has(picked) ? picked : undefined,
				},
			],
			primary_action_label: __("Add"),
			primary_action: ({ role }) => {
				dialog.hide();
				save_roles(engine, data, [...data.roles, role]);
			},
		});
		dialog.show();
	}

	function remove_role(engine, data, role) {
		frappe.confirm(
			__("Remove {0} from {1}? Users who only have this role will no longer be able to open it.", [
				`<b>${frappe.utils.escape_html(role)}</b>`,
				`<b>${frappe.utils.escape_html(data.name)}</b>`,
			]),
			() => save_roles(engine, data, data.roles.filter((r) => r !== role))
		);
	}

	function reset_roles(engine, data) {
		const type_label = __(data.screen_type).toLowerCase();
		const roles = data.standard_roles.map((r) => frappe.utils.escape_html(__(r))).join(", ");
		frappe.confirm(
			roles
				? __("Go back to the {0}'s own roles: {1}?", [type_label, roles])
				: __(
						"The {0} has no roles of its own, so after reset every user can open it. Continue?",
						[type_label]
				  ),
			() =>
				frappe
					.xcall(API + "reset_screen_roles", {
						screen_type: data.screen_type,
						name: data.name,
					})
					.then((updated) => show_saved(engine, updated))
		);
	}

	function save_roles(engine, data, roles) {
		frappe
			.xcall(API + "set_screen_roles", {
				screen_type: data.screen_type,
				name: data.name,
				roles,
			})
			.then((updated) => show_saved(engine, updated));
	}

	function show_saved(engine, data) {
		frappe.show_alert({ message: __("Saved"), indicator: "green" });
		// only redraw if the user is still on this report/page
		const s = engine.screen;
		if (s && s.screen_type === data.screen_type && s.name === data.name) {
			render_screen(engine, data);
		}
	}

	// ---- role-only view: reports and pages the role can open ----

	function show_role_screens(engine, role) {
		const view_id = engine.view_id;
		frappe.xcall(API + "get_role_screens", { role }).then((screens) => {
			if (view_id !== engine.view_id) return;
			const esc = frappe.utils.escape_html;

			const $section = $(`<div class="mt-5">
				<h5>${__("Reports and pages {0} can open", [esc(__(role))])}</h5>
			</div>`).appendTo(engine.body);

			if (!screens.length) {
				$section.append(`<p class="text-muted">${__("None")}</p>`);
				return;
			}

			const $tbody = $(`<div class="table-responsive">
				<table class="table table-borderless">
					<thead><tr>
						<th style="width: 120px">${__("Type")}</th>
						<th>${__("Name")}</th>
					</tr></thead>
					<tbody></tbody>
				</table>
			</div>`)
				.appendTo($section)
				.find("tbody");

			screens.forEach((s) => {
				const href = `/app/permission-manager/${s.screen_type}/${encodeURIComponent(s.name)}`;
				$tbody.append(`<tr>
					<td>${__(s.screen_type)}</td>
					<td><a href="${href}">${esc(__(s.label))}</a></td>
				</tr>`);
			});
		});
	}
})();
