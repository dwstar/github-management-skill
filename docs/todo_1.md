# TODO 1: 需求文档与现有项目结构冲突分析

对照对象：

- 需求文档：`docs/securtiy-requirement.md`（Requirements Specification v2.0）
- 现有治理与结构：`AGENTS.md`、`README.md`、`skill-manifest.yaml`、`skill/SKILL.md`、`docs/versioning-and-packaging.md`、`tests/`

结论：**有冲突。** 冲突不只是目录名字不一样，而是两套产品边界和两套打包模型叠在一起。需求文档第 19 节如果按字面落地，当前安装器和校验会直接失败；即便把目录改名塞进现有结构，第 1–15 节要求的建仓、改可见性、受控 push，也会和现有治理规则、测试一起撞车。

现有仓库已经是一套可安装 Skill 的 Source Repository。`skill/` 是唯一运行时载荷，`skill-manifest.yaml` 是安装白名单，`tools/`、`tests/`、`docs/` 和根目录治理文件都不进安装包。需求文档第 20 节其实承认了这套基础设施。真正打架的，是第 19 节画出来的另一棵树，以及整份文档把 Skill 从“接管已有本地仓库”扩成“一键创建并发布 GitHub 仓库”。

`docs/securtiy-requirement.md` 放在 `docs/` 是对的，开发文档本来就不该进安装包。问题出在需求内容，而不是这份文件的存放位置。

---

## 1. 文档自己也没对齐

第 19 节写明那棵树是逻辑起点，第 20 节又要求遵守现有 Skill 基础设施。这两段如果同时当真，实现时会不知道该听哪边。

第 19 节提议的根目录是：

```text
SKILL.md
config/
skill/init-repository/
skill/create-github-repository/
...
tests/unit|integration|security|acceptance
```

当前仓库实际是：

```text
skill/SKILL.md
skill/scripts/
skill/policies/
skill/templates/
tools/
tests/          # 扁平测试文件
docs/
skill-manifest.yaml
```

---

## 2. 按现有打包规则，第 19 节会直接失败

当前 Manifest 只批准三个运行时目录：`skill/scripts`、`skill/policies`、`skill/templates`。入口是 `skill/SKILL.md`。安装时剥掉 `skill/` 前缀，拷到 `~/.dwstar/skills/github-management-skill`。

如果按第 19 节原样建目录，会撞上这些已经写死的规则：

| 需求文档的放法 | 当前项目会怎样 |
|---|---|
| 根目录 `SKILL.md` | 不会被安装。安装包入口必须是 `skill/SKILL.md` |
| 根目录 `config/*.yaml` | 不会被安装。运行时依赖必须在 `skill/` 里 |
| `skill/init-repository/` 等新目录 | 打包失败。未批准目录会 fail closed |
| `skill/policies/*.yaml` | 打包失败。`skill/policies` 目前只允许 `.md` 和 `.json` |
| 无扩展名的 Git hook 文件 | 打包失败。未知类型和 extensionless 文件都会被拒 |
| `tests/unit/` 等 | 可以建，因为 `tests/` 本来就不安装。这只是开发布局差异 |

已批准目录下面加子目录是允许的，例如现有的 `skill/templates/common/`。所以模块化本身没问题，问题是第 19 节把模块放到了安装器不认识的位置，并且把运行时配置放到了仓库根目录。

还有一处容易漏：需求要求把本地安全控制装进目标仓库，包括 Git hooks、secret scanning、完整性检查。当前 Skill 明确写了，不要把本 Skill 的管理脚本和策略复制进目标仓库，除非用户明确要求。这会改变 `skill/templates/` 的职责：它现在只负责按仓库类型补标准文件，以后还要负责向目标仓库投放可执行的安全控制。

---

## 3. 结构冲突背后，是产品边界已经换了

只改目录解决不了真正的冲突。当前项目的安全边界写在 `AGENTS.md`、`README.md`、`skill/SKILL.md` 和测试里，而且是互相咬合的。

当前 Skill 只处理用户已经 clone 好的本地仓库。它不跑 `git init`，不创建 GitHub 仓库，不用 `gh` 或 GitHub API，不改可见性，不管理账号和 token，也绝不 `git push`。可见性只是用户口头输入，报告里会标明未验证。提交前做本地安全审计，push 留给用户。

需求文档 v2.0 要求的是另一件事：`github-management-skill init` 一键完成本地初始化、创建远程仓库、设置可见性、配置 GitHub 安全项、安装本地控制、在强制检查通过后做一次受控的首次 push，再回读配置并生成报告。它还要求 `publish`、`security apply`，以及 Rulesets / Branch Protection 适配器。

这会直接打到现有测试和脚本：

- `REP-001` 要求非 Git 目录失败，且不得创建 `.git`
- `SAF-001` 静态扫描禁止 `git push`、`gh`、`api.github.com`
- `SAF-002` 动态 shim 禁止 `push` 和 `init`
- `CFG-003` 要求可见性标记为 user-provided、unverified
- `verify_repo.sh` 在非 Git 目录会明确拒绝，并写明本 Skill 从不执行 `git init`

所以这不是“加几个模块目录就能兼容”。要满足 v2.0，必须先改产品边界，再改 Manifest、入口说明、测试计划和安全不变量。否则新代码一进仓库，现有测试就会把它判失败。

---

## 4. 哪些地方其实是对齐的

需求文档并没有整份推翻现有项目。这些点可以保留：

- 安装位置仍是 `~/.dwstar/skills`
- Manifest 仍应作为安装唯一事实来源
- 跨 Codex / Cursor / Claude 的 harness 链接模型可以继续用
- 策略定义和 GitHub API 实现分开，这个原则和现有 `skill/policies/` 是同方向的
- 失败即停、不打印密钥、不自动降级安全配置，和现有 fail-closed 风格一致
- `tests/`、`docs/` 不进入安装包，这一点两边一致

现有仓库也已经有一部分 v2 想要的能力：分层策略、工作区/暂存区/历史扫描、密钥脱敏、提交前人工确认。缺的是 GitHub 侧能力检测、服务端强制、安全报告状态模型，以及 bootstrap 生命周期。

---

## 5. 如果下一步要落地，结构上更稳的做法

更稳的做法是保住现在的 Source / Package 分离，把第 19 节当成模块职责图，而不是照抄目录。

运行时策略继续放 `skill/policies/`。如果坚持 YAML，就要改 Manifest 的扩展名白名单和对应测试；如果继续用 JSON，可以少动打包层。执行逻辑继续放 `skill/scripts/`，需要时加子目录。要装进目标仓库的 hook、扫描配置、报告目录约定，做成 `skill/templates/` 下的 `.tmpl`，不要把无扩展名 hook 直接放进安装包。`config/` 如果是运行时依赖，只能进 `skill/` 下某个已批准或新批准的目录，不能放仓库根。

真正需要先拍板的，是产品范围：v2.0 是替换当前 local-first Skill，还是在现有边界上只补本地安全和报告。前一种是重大版本变更，目录、Manifest、测试、`SKILL.md`、`AGENTS.md` 都要一起改。后一种可以基本沿用现有结构，但第 1、4、15、21 节里关于建仓、改可见性、受控 push 的验收标准就不能原样保留。

---

## 6. 待决事项

- [x] 确认 v2.0 是替换当前 local-first Skill，还是在现有边界上增量扩展：本次只在现有边界上增加 Gitleaks、发布前扫描和本地 hook
- [x] 确认第 19 节目录树作废，改为映射到现有 `skill/scripts`、`skill/policies`、`skill/templates`
- [x] 确认运行时策略格式：继续 JSON
- [x] 确认是否允许 Skill 向目标仓库安装 hooks / 本地安全控制：允许，但只装到本地 `.git/hooks/`，不提交
- [x] 发布门禁只靠 `pre-push` hook
- [ ] 若后续采纳完整 v2.0 产品边界，再改治理文件中的建仓、可见性和 push 边界

## 7. 本次已落地的增量

现有 Skill 原本已经支持配置已有仓库：校验已 clone 的本地仓库、只读检查远程、按类型补标准文件、保留已有内容、审计后经确认提交。它不会 `git init`，也不会创建远程仓库。

本次在该基础上增加：

- `scripts/gitleaks_scan.py`：`probe` / `history` 降级报告，`staged` / `push` 失败即阻断
- `scripts/install_hooks.py`：预览后经确认安装本地 `pre-commit` 与 `pre-push`
- 模板：`templates/gitleaks/gitleaks.toml.tmpl`、`templates/githooks/*.tmpl`
- 历史发现改为报告并写入本地 `.git/gms/` 基线，不再单独阻断新提交
- 文档与测试同步更新
- Gitleaks 仍由用户自行安装；README 与 Skill 只提供检测和安装指引，不自动执行安装
