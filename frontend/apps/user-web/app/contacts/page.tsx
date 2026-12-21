"use client";

import {
  createApiClient,
  type ContactGroup,
  type EmailContact,
} from "@harness/api-client";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Icon,
  PageHeader,
  cn,
  formatDateTime,
  useConfirm,
  useToast,
} from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

export default function ContactsPage() {
  const { t } = useI18n();
  const toast = useToast();
  const confirm = useConfirm();
  const [contacts, setContacts] = useState<EmailContact[]>([]);
  const [groups, setGroups] = useState<ContactGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [search, setSearch] = useState("");
  const [filterGroupId, setFilterGroupId] = useState("");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkGroupId, setBulkGroupId] = useState("");
  const [newGroupName, setNewGroupName] = useState("");
  const [editingGroupId, setEditingGroupId] = useState<string | null>(null);
  const [editingGroupName, setEditingGroupName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newDisplayName, setNewDisplayName] = useState("");
  const [newNote, setNewNote] = useState("");
  const [newContactGroupIds, setNewContactGroupIds] = useState<string[]>([]);

  async function load() {
    const token = requireAccessToken();
    if (!token) return;
    setLoading(true);
    try {
      const client = createApiClient();
      const [contactList, groupList] = await Promise.all([
        client.contacts(token),
        client.contactGroups(token),
      ]);
      setContacts(contactList);
      setGroups(groupList);
    } catch (caught) {
      toast.error("加载失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const filteredContacts = contacts.filter((contact) => {
    const needle = search.trim().toLowerCase();
    if (
      needle &&
      !`${contact.email_address} ${contact.display_name} ${contact.note}`
        .toLowerCase()
        .includes(needle)
    ) {
      return false;
    }
    if (filterGroupId === "__ungrouped__") return contact.groups.length === 0;
    if (filterGroupId) return contact.groups.some((group) => group.id === filterGroupId);
    return true;
  });

  const selectedSet = new Set(selectedIds);
  const allFilteredSelected =
    filteredContacts.length > 0 &&
    filteredContacts.every((contact) => selectedSet.has(contact.id));

  function toggleSelected(contactId: string) {
    setSelectedIds((ids) =>
      ids.includes(contactId) ? ids.filter((id) => id !== contactId) : [...ids, contactId],
    );
  }

  function toggleAllFiltered() {
    if (allFilteredSelected) {
      const visible = new Set(filteredContacts.map((contact) => contact.id));
      setSelectedIds((ids) => ids.filter((id) => !visible.has(id)));
    } else {
      setSelectedIds((ids) => [
        ...new Set([...ids, ...filteredContacts.map((contact) => contact.id)]),
      ]);
    }
  }

  async function createGroup() {
    const token = getAccessToken();
    if (!token) return;
    const name = newGroupName.trim();
    if (!name) {
      toast.warning("请输入分组名称");
      return;
    }
    setBusy(true);
    try {
      await createApiClient().createContactGroup(token, { name });
      setNewGroupName("");
      toast.success("分组已创建");
      await load();
    } catch (caught) {
      toast.error("创建分组失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function renameGroup(groupId: string) {
    const token = getAccessToken();
    if (!token) return;
    const name = editingGroupName.trim();
    if (!name) {
      toast.warning("请输入分组名称");
      return;
    }
    setBusy(true);
    try {
      await createApiClient().updateContactGroup(token, groupId, { name });
      setEditingGroupId(null);
      setEditingGroupName("");
      toast.success("分组已更新");
      await load();
    } catch (caught) {
      toast.error("更新分组失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function deleteGroup(group: ContactGroup) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: `删除分组“${group.name}”？`,
      description: "分组中的联系人不会被删除，但会移出该分组。",
      confirmLabel: "删除分组",
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    try {
      await createApiClient().deleteContactGroup(token, group.id);
      if (filterGroupId === group.id) setFilterGroupId("");
      if (bulkGroupId === group.id) setBulkGroupId("");
      toast.success("分组已删除");
      await load();
    } catch (caught) {
      toast.error("删除分组失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function createContact() {
    const token = getAccessToken();
    if (!token) return;
    const email = newEmail.trim();
    if (!email || !email.includes("@")) {
      toast.warning("请输入有效的邮箱地址");
      return;
    }
    setBusy(true);
    try {
      await createApiClient().createContact(token, {
        email_address: email,
        display_name: newDisplayName.trim(),
        note: newNote.trim(),
        group_ids: newContactGroupIds,
      });
      setNewEmail("");
      setNewDisplayName("");
      setNewNote("");
      setNewContactGroupIds([]);
      toast.success("联系人已添加");
      await load();
    } catch (caught) {
      toast.error("添加联系人失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function deleteContact(contact: EmailContact) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: `删除联系人“${contact.display_name || contact.email_address}”？`,
      description: "删除后不会影响已发送邮件或历史记录。",
      confirmLabel: "删除",
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    try {
      await createApiClient().deleteContact(token, contact.id);
      setSelectedIds((ids) => ids.filter((id) => id !== contact.id));
      toast.success("联系人已删除");
      await load();
    } catch (caught) {
      toast.error("删除联系人失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function addSelectedToGroup() {
    const token = getAccessToken();
    if (!token || !bulkGroupId || selectedIds.length === 0) return;
    setBusy(true);
    try {
      await createApiClient().addContactGroupMembers(token, bulkGroupId, selectedIds);
      const group = groups.find((item) => item.id === bulkGroupId);
      toast.success(
        selectedIds.length > 1
          ? `已将 ${selectedIds.length} 位联系人加入“${group?.name ?? "分组"}”`
          : `已加入“${group?.name ?? "分组"}”`,
      );
      setSelectedIds([]);
      await load();
    } catch (caught) {
      toast.error("加入分组失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function removeSelectedFromCurrentGroup() {
    const token = getAccessToken();
    if (!token || !filterGroupId || filterGroupId === "__ungrouped__" || selectedIds.length === 0) {
      return;
    }
    setBusy(true);
    try {
      await Promise.all(
        selectedIds.map((contactId) =>
          createApiClient().removeContactGroupMember(token, filterGroupId, contactId),
        ),
      );
      toast.success("已将所选联系人移出当前分组");
      setSelectedIds([]);
      await load();
    } catch (caught) {
      toast.error("移出分组失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  function toggleNewContactGroup(groupId: string) {
    setNewContactGroupIds((ids) =>
      ids.includes(groupId) ? ids.filter((id) => id !== groupId) : [...ids, groupId],
    );
  }

  return (
    <main className="page">
      <PageHeader
        icon="users"
        title="联系人与分组"
        description="保存来信发件人或手动添加联系人，按同事、客户、项目等分组管理；写邮件时可选择联系人或整个分组，也可直接输入新邮箱。"
        actions={
          <Button variant="secondary" icon="refresh" loading={loading} onClick={() => void load()}>
            刷新
          </Button>
        }
      />

      <div className="split-layout">
        <Card>
          <div className="card-header">
            <h2 className="card-title">
              <Icon name="tag" size={16} className="card-title-icon" />
              发件人分组
            </h2>
            <Badge>{groups.length}</Badge>
          </div>
          <div className="card-body stack">
            <Field label="新建分组" htmlFor="new-group-name">
              <div className="flex gap-2 items-center">
                <input
                  id="new-group-name"
                  className="input"
                  value={newGroupName}
                  onChange={(event) => setNewGroupName(event.target.value)}
                  placeholder="例如：同事、客户、项目组"
                />
                <Button icon="plus" loading={busy} onClick={() => void createGroup()}>
                  新建
                </Button>
              </div>
            </Field>
            {groups.length === 0 ? (
              <EmptyState
                icon="tag"
                title="还没有分组"
                description="创建分组后，可批量将联系人加入分组，发件时一键选择整个分组。"
              />
            ) : (
              <div className="stack-sm">
                {groups.map((group) => (
                  <div key={group.id} className="item-card">
                    {editingGroupId === group.id ? (
                      <div className="flex gap-2 items-center wrap">
                        <input
                          className="input input-sm"
                          value={editingGroupName}
                          onChange={(event) => setEditingGroupName(event.target.value)}
                          aria-label="分组名称"
                        />
                        <Button
                          size="sm"
                          icon="check"
                          loading={busy}
                          onClick={() => void renameGroup(group.id)}
                        >
                          保存
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          icon="x"
                          disabled={busy}
                          onClick={() => {
                            setEditingGroupId(null);
                            setEditingGroupName("");
                          }}
                        >
                          取消
                        </Button>
                      </div>
                    ) : (
                      <div className="item-title">
                        <button
                          type="button"
                          className={cn(
                            "btn btn-ghost btn-sm",
                            filterGroupId === group.id && "active",
                          )}
                          onClick={() =>
                            setFilterGroupId((current) =>
                              current === group.id ? "" : group.id,
                            )
                          }
                        >
                          <Icon name="tag" size={14} />
                          {group.name}
                        </button>
                        <Badge>{group.member_count} 人</Badge>
                        <Button
                          size="sm"
                          variant="ghost"
                          icon="pen"
                          disabled={busy}
                          onClick={() => {
                            setEditingGroupId(group.id);
                            setEditingGroupName(group.name);
                          }}
                        >
                          重命名
                        </Button>
                        <Button
                          size="sm"
                          variant="danger-soft"
                          icon="trash"
                          disabled={busy}
                          onClick={() => void deleteGroup(group)}
                        >
                          删除
                        </Button>
                      </div>
                    )}
                    {group.description ? <div className="item-desc">{group.description}</div> : null}
                    <div className="text-xs text-faint">
                      更新于 {formatDateTime(group.updated_at)}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>

        <Card>
          <div className="card-header">
            <h2 className="card-title">
              <Icon name="user" size={16} className="card-title-icon" />
              新增联系人
            </h2>
          </div>
          <div className="card-body stack">
            <div className="form-grid">
              <Field label="邮箱地址" htmlFor="new-contact-email">
                <input
                  id="new-contact-email"
                  className="input"
                  value={newEmail}
                  onChange={(event) => setNewEmail(event.target.value)}
                  placeholder="name@example.com"
                />
              </Field>
              <Field label="显示名称" optional htmlFor="new-contact-name">
                <input
                  id="new-contact-name"
                  className="input"
                  value={newDisplayName}
                  onChange={(event) => setNewDisplayName(event.target.value)}
                  placeholder="张三 / 客户采购"
                />
              </Field>
            </div>
            <Field label="备注" optional htmlFor="new-contact-note">
              <input
                id="new-contact-note"
                className="input"
                value={newNote}
                onChange={(event) => setNewNote(event.target.value)}
                placeholder="公司、职位或合作事项"
              />
            </Field>
            {groups.length > 0 ? (
              <Field label="加入分组" optional>
                <div className="flex gap-2 wrap">
                  {groups.map((group) => (
                    <button
                      key={group.id}
                      type="button"
                      className={cn(
                        "btn btn-sm",
                        newContactGroupIds.includes(group.id)
                          ? "btn-primary"
                          : "btn-secondary",
                      )}
                      onClick={() => toggleNewContactGroup(group.id)}
                    >
                      {newContactGroupIds.includes(group.id) ? "✓ " : ""}
                      {group.name}
                    </button>
                  ))}
                </div>
              </Field>
            ) : null}
            <div className="form-actions">
              <Button icon="plus" loading={busy} onClick={() => void createContact()}>
                添加联系人
              </Button>
            </div>
          </div>
        </Card>
      </div>

      <Card className="mt-5 list-card">
        <div className="card-header">
          <h2 className="card-title">
            <Icon name="users" size={16} className="card-title-icon" />
            联系人
          </h2>
          <Badge>{filteredContacts.length}</Badge>
        </div>
        <div className="card-body stack">
          <div className="flex gap-3 items-center wrap">
            <input
              className="input"
              style={{ maxWidth: 320 }}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="搜索姓名、邮箱或备注"
            />
            <select
              className="select"
              style={{ maxWidth: 220 }}
              value={filterGroupId}
              onChange={(event) => {
                setFilterGroupId(event.target.value);
                setSelectedIds([]);
              }}
            >
              <option value="">全部联系人</option>
              <option value="__ungrouped__">未分组</option>
              {groups.map((group) => (
                <option key={group.id} value={group.id}>
                  {group.name}（{group.member_count}）
                </option>
              ))}
            </select>
            <span className="grow" />
            {selectedIds.length > 0 ? (
              <span className="text-sm text-muted">已选 {selectedIds.length} 人</span>
            ) : null}
            {selectedIds.length > 0 && groups.length > 0 ? (
              <>
                <select
                  className="select"
                  style={{ maxWidth: 180 }}
                  value={bulkGroupId}
                  onChange={(event) => setBulkGroupId(event.target.value)}
                >
                  <option value="">选择分组</option>
                  {groups.map((group) => (
                    <option key={group.id} value={group.id}>
                      {group.name}
                    </option>
                  ))}
                </select>
                <Button
                  size="sm"
                  icon="plus"
                  disabled={busy || !bulkGroupId}
                  onClick={() => void addSelectedToGroup()}
                >
                  加入分组
                </Button>
              </>
            ) : null}
            {selectedIds.length > 0 &&
            filterGroupId &&
            filterGroupId !== "__ungrouped__" ? (
              <Button
                size="sm"
                variant="secondary"
                icon="x"
                disabled={busy}
                onClick={() => void removeSelectedFromCurrentGroup()}
              >
                移出当前分组
              </Button>
            ) : null}
          </div>

          {filteredContacts.length > 0 ? (
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={allFilteredSelected}
                onChange={toggleAllFiltered}
              />
              全选当前列表
            </label>
          ) : null}

          {loading && contacts.length === 0 ? (
            <p className="text-sm text-muted">加载中…</p>
          ) : filteredContacts.length === 0 ? (
            <EmptyState
              icon="users"
              title="暂无联系人"
              description="可在邮件详情页点击“保存发件人”，或在上方手动新增联系人。"
            />
          ) : (
            filteredContacts.map((contact) => (
              <div key={contact.id} className="item-card">
                <div className="item-title">
                  <input
                    type="checkbox"
                    checked={selectedSet.has(contact.id)}
                    onChange={() => toggleSelected(contact.id)}
                    aria-label={`选择 ${contact.email_address}`}
                  />
                  <span className="grow">
                    {contact.display_name || contact.email_address}
                    <span className="text-xs text-muted" style={{ fontWeight: 400 }}>
                      {" "}
                      &lt;{contact.email_address}&gt;
                    </span>
                  </span>
                  <Badge tone={contact.source === "received" ? "info" : "neutral"}>
                    {contact.source === "received" ? "来自邮件" : "手动添加"}
                  </Badge>
                  <Button
                    size="sm"
                    variant="danger-soft"
                    icon="trash"
                    disabled={busy}
                    onClick={() => void deleteContact(contact)}
                  >
                    删除
                  </Button>
                </div>
                {contact.note ? <div className="item-desc">{contact.note}</div> : null}
                <div className="item-meta-row">
                  {contact.groups.length > 0 ? (
                    contact.groups.map((group) => (
                      <span key={group.id} className="chip">
                        <Icon name="tag" size={12} />
                        {group.name}
                      </span>
                    ))
                  ) : (
                    <span className="chip">未分组</span>
                  )}
                  <span className="chip">
                    <Icon name="clock" size={12} />
                    保存于 {formatDateTime(contact.created_at)}
                  </span>
                </div>
              </div>
            ))
          )}
        </div>
      </Card>
    </main>
  );
}
