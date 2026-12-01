//! 星尘闪连 3.0 桌面壳（Slint 原生控件，零 WebView）。
//!
//! 分工很硬：**界面不做任何判断** —— 读配置、跑检查、自检都在 [`model`] 里，
//! 这样 Slint 之外的逻辑都能在 `cargo test` 里验证（不用弹窗口 ✓）。
//!
//! 线程模型：网络请求是阻塞的 → 放到工作线程，结果用 `invoke_from_event_loop`
//! 回主线程更新界面（Slint 的界面属性只能在事件循环线程改 ✓）。

mod model;
mod worker;

use drcom_core::{instance, platform};
use slint::{ComponentHandle, ModelRc, SharedString, VecModel, Weak};
use std::cell::RefCell;
use std::rc::Rc;

slint::include_modules!();

/// 单实例占用的本地端口（回环地址，高位端口 ✓）。
const INSTANCE_PORT: u16 = 47653;

thread_local! {
    /// 单实例 guard 放在**主线程本地**：更新成功后要「先放端口 → 再拉起新程序 → 退出」✓。
    ///
    /// 为什么不用 Rc 传进回调：invoke_from_event_loop 的闭包要求 Send，而 Rc 不是 Send ✗；
    /// 这个回调本来就在主线程上跑，thread_local 正好（不需要跨线程 ✓）。
    static INSTANCE_GUARD: RefCell<Option<instance::InstanceGuard>> = const { RefCell::new(None) };
}

fn main() -> Result<(), slint::PlatformError> {
    // 单实例：已经有一个在跑时，把它的窗口叫到前面，自己安静退出 ✓
    let instance_guard = match instance::acquire(INSTANCE_PORT) {
        Ok(instance::Acquire::First(guard)) => Some(guard),
        Ok(instance::Acquire::AlreadyRunning) => {
            let reached = instance::request_focus(INSTANCE_PORT);
            println!(
                "{} 已经在运行了{}",
                drcom_core::APP_NAME,
                if reached { "，已把它的窗口叫到前面 ✓" } else { "（叫不动它，去任务栏看看 ✓）" }
            );
            return Ok(());
        }
        Err(e) => {
            // 拿不到端口也没关系：宁可多开一个，也不能不让用户用 ✗
            eprintln!("单实例检查跳过：{}", e);
            None
        }
    };

    INSTANCE_GUARD.with(|slot| *slot.borrow_mut() = instance_guard);

    // 上次更新留下的旧文件（.old-* / .incoming-* / .rollback-*）在启动时清一次 ✓
    // （上次的旧 exe 当时还被进程占着删不掉；现在它已经不在了 → 这里能清掉 ✓）
    if let Ok(exe) = std::env::current_exe() {
        for warning in drcom_core::update_apply::cleanup_stale_for_exe(&exe) {
            eprintln!("[更新] {}", warning);
        }
    }

    let ui = AppWindow::new()?;
    apply(&ui, &model::collect());
    // 「更新」行的初始文案：只读版本与配置拼出来（**不发任何网络请求** ✓）——
    // 3.0 M4 的 GUI 入口是纯手动的：启动时绝不自动检查更新 ✗（与 auto_update_enabled 无关 ✓）
    set_update(&ui, "info", &model::update_idle_line());
    // 「版本回滚」区的初始内容：备份在安装目录里，只读扫一遍（**不联网** ✓）
    apply_rollback(&ui, &model::rollback_view());

    // ── v3.0 OOBE（首次运行引导，preview.8）：账号 / 密码缺一就弹三步引导 ✓ ──
    //   与 2.x v2.1.4.0 的 Web 版同一口径：配好之后自然不再出现（不落任何标记 ✓），
    //   「稍后再说」只关这一次、不改配置 ✓。
    let oobe = model::oobe_view();
    ui.set_oobe_account(SharedString::from(oobe.account.as_str()));
    ui.set_oobe_suffix(SharedString::from(oobe.suffix.as_str()));
    ui.set_oobe_visible(oobe.needed);

    // 下一步：校验 → 保存 → 真跑一次登录（会联网 → 工作线程 + 回主线程 ✓）
    let weak = ui.as_weak();
    ui.on_oobe_submit(move |account, suffix, password, password2| {
        let Some(ui) = weak.upgrade() else { return };
        ui.set_oobe_busy(true);
        ui.set_oobe_step(2);
        ui.set_oobe_message(SharedString::from(""));
        ui.set_oobe_message_kind(SharedString::from("info"));
        let weak_back = ui.as_weak();
        std::thread::spawn(move || {
            let (kind, text) = model::oobe_submit(
                account.as_str(),
                suffix.as_str(),
                password.as_str(),
                password2.as_str(),
            );
            let _ = slint::invoke_from_event_loop(move || {
                if let Some(ui) = weak_back.upgrade() {
                    ui.set_oobe_busy(false);
                    ui.set_oobe_message(SharedString::from(text.as_str()));
                    ui.set_oobe_message_kind(SharedString::from(kind.as_str()));
                    if kind == "ok" {
                        ui.set_oobe_step(3);
                        apply(&ui, &model::collect());
                    } else {
                        // 校验失败 / 已保存但这次验证没成功：回第 1 步就地改、再点「下一步」✓
                        ui.set_oobe_step(1);
                    }
                }
            });
        });
    });

    // 「稍后再说」/「完成」：只关掉这一次（不改配置、不写标记 ✓）
    let weak = ui.as_weak();
    ui.on_oobe_skip(move || {
        if let Some(ui) = weak.upgrade() {
            ui.set_oobe_visible(false);
        }
    });
    let weak = ui.as_weak();
    ui.on_oobe_finish(move || {
        if let Some(ui) = weak.upgrade() {
            ui.set_oobe_visible(false);
        }
    });

    // 刷新状态
    let weak = ui.as_weak();
    ui.on_refresh(move || {
        if let Some(ui) = weak.upgrade() {
            apply(&ui, &model::collect());
            set_result(&ui, "ok", "已刷新状态 ✓");
        }
    });

    // 运行自检（很快，直接在主线程跑 ✓）
    let weak = ui.as_weak();
    ui.on_do_selfcheck(move || {
        let (kind, text) = model::run_selfcheck();
        if let Some(ui) = weak.upgrade() {
            set_result(&ui, &kind, &text);
        }
    });

    // 立即检查（会联网 → 工作线程 + 回主线程 ✓）
    let weak = ui.as_weak();
    ui.on_do_check(move || {
        let Some(ui) = weak.upgrade() else { return };
        ui.set_busy(true);
        set_result(&ui, "info", "检查中…（最多等 12 秒）");
        let weak_back = ui.as_weak();
        std::thread::spawn(move || {
            let (kind, text) = model::run_check();
            let _ = slint::invoke_from_event_loop(move || {
                if let Some(ui) = weak_back.upgrade() {
                    set_result(&ui, &kind, &text);
                    ui.set_busy(false);
                }
            });
        });
    });

    // 检查更新（M4）：**用户点了才联网** ✓ —— 会起 curl / 等网络，
    // 所以和「立即检查」同一个形状：工作线程跑，结果用 invoke_from_event_loop 回主线程 ✓
    // （检查期间只禁用「检查更新」自己，界面其余部分照常能用 ✓）
    let weak = ui.as_weak();
    ui.on_check_update(move || {
        let Some(ui) = weak.upgrade() else { return };
        if ui.get_update_installing() {
            return; // 安装中不许再查（防连点 ✓）
        }
        ui.set_update_busy(true);
        set_update(&ui, "info", "检查中…（网络最多等 8 秒，界面照常能用 ✓）");
        let weak_back = ui.as_weak();
        worker::spawn_update_check(move |check| {
            let available = check.is_available();
            let _ = slint::invoke_from_event_loop(move || {
                if let Some(ui) = weak_back.upgrade() {
                    let (kind, text) =
                        model::format_update_check(&check, &drcom_core::app_version());
                    set_update(&ui, &kind, &text);
                    // 只有真的「有更新」才让「下载并安装」按钮出现（不留死按钮 ✗）
                    ui.set_update_available(available);
                    ui.set_update_busy(false);
                }
            });
        });
    });

    // 「下载并安装」（M4 第二块）：下载 → SHA256 → 解包 → 备份 → 换 exe → 重启 ✓
    // 会联网 + 会写安装目录 → 照旧在后台线程跑；成功之后**先放单实例端口、再拉起新程序、
    // 最后退出旧进程**（顺序反了新的自己会被踢回来 ✗）。
    let weak = ui.as_weak();
    ui.on_install_update(move || {
        let Some(ui) = weak.upgrade() else { return };
        if ui.get_update_busy() || ui.get_update_installing() {
            return; // 检查中 / 安装中都不许再点（防连点 ✓）
        }
        ui.set_update_installing(true);
        set_update(
            &ui,
            "info",
            "下载并安装中…（下载 → SHA256 校验 → 备份 → 换文件，可能需要几十秒）",
        );
        let weak_back = ui.as_weak();
        worker::spawn_update_install(move |result| {
            let (kind, text) = model::format_install_result(&result);
            let restart_path = match &result {
                Ok(report) => Some(report.new_exe.clone()),
                Err(_) => None,
            };
            let _ = slint::invoke_from_event_loop(move || {
                let Some(ui) = weak_back.upgrade() else { return };
                ui.set_update_installing(false);
                set_update(&ui, &kind, &text);
                let Some(new_exe) = restart_path else {
                    ui.set_update_available(true); // 失败可重试 ✓
                    return;
                };
                // ① 先放掉单实例端口（否则新的自己会被当成第二个实例踢回来 ✗）
                INSTANCE_GUARD.with(|slot| *slot.borrow_mut() = None);
                // ② 拉起新程序（脱离当前控制台 ✓）
                match drcom_core::update_apply::restart_detached(&new_exe) {
                    Ok(()) => {
                        // ③ 让「已安装 X，正在重启…」这行真的画出来，再退出旧进程 ✓
                        slint::Timer::single_shot(std::time::Duration::from_millis(900), || {
                            let _ = slint::quit_event_loop();
                        });
                    }
                    Err(error) => {
                        ui.set_update_available(false);
                        set_update(
                            &ui,
                            "warn",
                            &format!("已安装，但自动重启失败：{}（请手动打开新程序）", error),
                        );
                    }
                }
            });
        });
    });

    // ── M4 收尾：「版本回滚」：先选版本（确认），再后台换文件 + 重启 ✓ ──
    // 两步确认：点版本只进入「确认回滚」状态，必须再点「确认回滚」才动盘 ✓
    let weak = ui.as_weak();
    ui.on_rollback_request(move |version| {
        if let Some(ui) = weak.upgrade() {
            if ui.get_rollback_busy() {
                return;
            }
            ui.set_rollback_pending(version);
        }
    });
    let weak = ui.as_weak();
    ui.on_rollback_cancel(move || {
        if let Some(ui) = weak.upgrade() {
            ui.set_rollback_pending(SharedString::from(""));
        }
    });
    let weak = ui.as_weak();
    ui.on_rollback_confirm(move || {
        let Some(ui) = weak.upgrade() else { return };
        let version = ui.get_rollback_pending().to_string();
        if version.is_empty() || ui.get_rollback_busy() {
            return;
        }
        ui.set_rollback_pending(SharedString::from(""));
        ui.set_rollback_busy(true);
        set_update(&ui, "info", "正在回滚…（校验备份 → 换文件，可能需要几秒）");
        let weak_back = ui.as_weak();
        worker::spawn_rollback(version, move |result| {
            let _ = slint::invoke_from_event_loop(move || {
                let Some(ui) = weak_back.upgrade() else { return };
                ui.set_rollback_busy(false);
                match result {
                    Ok(done) => {
                        set_update(&ui, "ok", &done.line);
                        apply_rollback(&ui, &model::rollback_view());
                        let Some(target) = done.restart else {
                            return;
                        };
                        // 与安装同一条重启路径：先放单实例端口 → 拉起新程序 → 退出旧进程 ✓
                        INSTANCE_GUARD.with(|slot| *slot.borrow_mut() = None);
                        match drcom_core::update_apply::restart_detached(&target) {
                            Ok(()) => {
                                slint::Timer::single_shot(std::time::Duration::from_millis(900), || {
                                    let _ = slint::quit_event_loop();
                                });
                            }
                            Err(error) => set_update(
                                &ui,
                                "warn",
                                &format!("已回滚，但自动重启失败：{}（请手动打开程序）", error),
                            ),
                        }
                    }
                    Err(error) => {
                        set_update(&ui, "danger", &error);
                        apply_rollback(&ui, &model::rollback_view());
                    }
                }
            });
        });
    });

    // 打开数据目录
    let weak = ui.as_weak();
    ui.on_open_data_dir(move || {
        if let Some(ui) = weak.upgrade() {
            match model::open_data_dir() {
                Ok(()) => set_result(&ui, "ok", "已打开数据目录 ✓"),
                Err(e) => set_result(&ui, "danger", &e),
            }
        }
    });

    // 设置窗口的句柄持有者（窗口必须一直有句柄，否则会被立刻释放 ✓）
    let settings_holder: Rc<RefCell<Option<SettingsWindow>>> = Rc::new(RefCell::new(None));
    let holder = settings_holder.clone();
    let weak_parent = ui.as_weak();
    ui.on_open_settings(move || {
        let Some(parent) = weak_parent.upgrade() else { return };
        open_settings(&holder, parent.as_weak());
    });

    // 主题两态：星尘风 ⇄ 深色（2.x 顶栏那个主题按钮，做成原生版 ✓）
    // 只切界面令牌，不落盘 —— 主题是纯外观，配置格式必须与 2.x 保持一致（R3 ✓）
    let weak = ui.as_weak();
    ui.on_toggle_theme(move || {
        if let Some(ui) = weak.upgrade() {
            let theme = ui.global::<Theme>();
            theme.set_dark(!theme.get_dark());
        }
    });

    // 第二个实例敲门 → 把窗口抬到前面 ✓（非阻塞轮询，不占线程池 ✗）
    let mut instance_timer: Option<slint::Timer> = None;
    if INSTANCE_GUARD.with(|slot| slot.borrow().is_some()) {
        let weak = ui.as_weak();
        let timer = slint::Timer::default();
        timer.start(
            slint::TimerMode::Repeated,
            std::time::Duration::from_millis(400),
            move || {
                // 更新成功时会把 guard 清空（端口已放）→ 这里自然就停了 ✓
                let hit = INSTANCE_GUARD.with(|slot| {
                    slot.borrow()
                        .as_ref()
                        .map(|guard| guard.poll_focus_request())
                        .unwrap_or(false)
                });
                if !hit {
                    return;
                }
                if let Some(ui) = weak.upgrade() {
                    let _ = ui.show(); // 再 show 一次 = 置顶 ✓
                    ui.window().request_redraw();
                }
            },
        );
        instance_timer = Some(timer); // 定时器必须活到 run() 结束（drop 即停 ✗）
    }
    let _keep_timer_alive = instance_timer;

    // —— v3.0：界面自带的后台检查（**不必装系统服务** ✓）；服务在跑时它会自动让位 ✓ ——
    let ui_weak_for_background = ui.as_weak();
    let background = worker::Worker::start();
    let background_for_ui = background.clone();
    let background_timer = slint::Timer::default();
    background_timer.start(
        slint::TimerMode::Repeated,
        std::time::Duration::from_millis(1000),
        move || {
            if let Some(ui) = ui_weak_for_background.upgrade() {
                ui.set_background_line(SharedString::from(
                    background_for_ui.snapshot().line.as_str(),
                ));
            }
        },
    );

    let result = ui.run();
    background.stop();
    drop(background_timer);
    result
}

/// 打开（或把已开着的抬到前面）设置窗口 ✓
fn open_settings(holder: &Rc<RefCell<Option<SettingsWindow>>>, parent: Weak<AppWindow>) {
    if let Some(existing) = holder.borrow().as_ref() {
        let _ = existing.show();
        return;
    }
    match SettingsWindow::new() {
        Ok(win) => {
            wire_settings(&win, holder.clone(), parent);
            apply_settings(&win, &model::settings_view());
            apply_profiles(&win, &model::profiles_view());
            apply_service(&win, &model::service_view());
            if let Err(e) = win.show() {
                eprintln!("打不开设置窗口：{}", e);
                return;
            }
            *holder.borrow_mut() = Some(win); // 句柄留着 → 窗口才活着 ✓
        }
        Err(e) => eprintln!("创建设置窗口失败：{}", e),
    }
}

/// 把视图模型写进设置窗口 ✓（密码**永不回显** ✓）
fn apply_settings(win: &SettingsWindow, view: &model::SettingsView) {
    win.set_host(SharedString::from(view.input.host.as_str()));
    win.set_port_text(SharedString::from(view.input.port_text.as_str()));
    win.set_account(SharedString::from(view.input.account.as_str()));
    win.set_suffix(SharedString::from(view.input.suffix.as_str()));
    win.set_interval_text(SharedString::from(view.input.interval_text.as_str()));
    win.set_wait_text(SharedString::from(view.input.wait_text.as_str()));
    win.set_guard_enabled(view.input.guard_enabled);
    win.set_guard_ssids(SharedString::from(view.input.guard_ssids.as_str()));
    win.set_guard_subnets(SharedString::from(view.input.guard_subnets.as_str()));
    win.set_auto_update(view.input.auto_update);
    win.set_password_text(SharedString::from(""));
    win.set_password_hint(SharedString::from(view.password_hint.as_str()));
    win.set_channel_label(SharedString::from(view.channel_label.as_str()));
    win.set_data_dir(SharedString::from(shorten_dir().as_str()));
    let choices: Vec<SharedString> = view
        .interval_choices
        .iter()
        .map(|choice| SharedString::from(choice.as_str()))
        .collect();
    win.set_interval_choices(ModelRc::new(VecModel::from(choices)));
    // 胶囊分段控件要高亮「第几个」：从当前值在选项里的位置算（纯展示映射，不是业务判断 ✓ R7）
    let interval_index = view
        .interval_choices
        .iter()
        .position(|choice| choice == &view.input.interval_text)
        .unwrap_or(0);
    win.set_interval_index(interval_index as i32);
    let (kind, text) = settings_message(view);
    win.set_message(SharedString::from(text.as_str()));
    win.set_message_kind(SharedString::from(kind.as_str()));
}

/// 校验/提示 → 设置窗口里那句话 ✓
fn settings_message(view: &model::SettingsView) -> (String, String) {
    if !view.errors.is_empty() {
        return (
            "danger".to_string(),
            format!(
                "有 {} 处要改：\n  - {}",
                view.errors.len(),
                view.errors.join("\n  - ")
            ),
        );
    }
    if !view.warnings.is_empty() {
        return (
            "warn".to_string(),
            format!("{}\n（这些只是提示，不阻断保存 ✓）", view.warnings.join("\n")),
        );
    }
    ("ok".to_string(), "看起来没问题 ✓ 改完记得点「保存」".to_string())
}

/// 从设置窗口读回表单 ✓
fn input_from(win: &SettingsWindow) -> model::FormInput {
    model::FormInput {
        host: win.get_host().to_string(),
        port_text: win.get_port_text().to_string(),
        account: win.get_account().to_string(),
        suffix: win.get_suffix().to_string(),
        interval_text: win.get_interval_text().to_string(),
        wait_text: win.get_wait_text().to_string(),
        guard_enabled: win.get_guard_enabled(),
        guard_ssids: win.get_guard_ssids().to_string(),
        guard_subnets: win.get_guard_subnets().to_string(),
        auto_update: win.get_auto_update(),
        password: win.get_password_text().to_string(),
    }
}

/// 设置窗口的按钮回调 ✓
fn wire_settings(
    win: &SettingsWindow,
    holder: Rc<RefCell<Option<SettingsWindow>>>,
    parent: Weak<AppWindow>,
) {
    let weak = win.as_weak();
    let parent_for_save = parent.clone();
    let parent_for_profile = parent.clone();
    win.on_save(move || {
        let Some(win) = weak.upgrade() else { return };
        let (kind, text) = model::settings_save(&input_from(&win));
        win.set_message(SharedString::from(text.as_str()));
        win.set_message_kind(SharedString::from(kind.as_str()));
        if kind == "ok" {
            win.set_password_text(SharedString::from("")); // 存了就清空输入框 ✓
            if let Some(parent) = parent_for_save.upgrade() {
                apply(&parent, &model::collect()); // 主界面立刻反映新配置 ✓
            }
        }
    });

    let weak = win.as_weak();
    win.on_test_connection(move || {
        let Some(win) = weak.upgrade() else { return };
        win.set_message(SharedString::from("测试中…（最多等 12 秒）"));
        win.set_message_kind(SharedString::from("info"));
        let (kind, text) = model::settings_test(&input_from(&win));
        win.set_message(SharedString::from(text.as_str()));
        win.set_message_kind(SharedString::from(kind.as_str()));
    });

    let weak = win.as_weak();
    win.on_refresh_view(move || {
        if let Some(win) = weak.upgrade() {
            apply_settings(&win, &model::settings_view());
            apply_profiles(&win, &model::profiles_view());
            apply_service(&win, &model::service_view());
        }
    });

    let weak = win.as_weak();
    win.on_open_data_dir(move || {
        if let Some(win) = weak.upgrade() {
            match model::open_data_dir() {
                Ok(()) => {
                    win.set_message(SharedString::from("已打开数据目录 ✓"));
                    win.set_message_kind(SharedString::from("ok"));
                }
                Err(e) => {
                    win.set_message(SharedString::from(e.as_str()));
                    win.set_message_kind(SharedString::from("danger"));
                }
            }
        }
    });

    // —— 方案页：存 / 应用 / 删 / 自动切换开关 ✓ ——
    let weak = win.as_weak();
    win.on_profile_save(move || {
        let Some(win) = weak.upgrade() else { return };
        let input = input_from(&win);
        let (kind, text) = model::profile_save(
            &input,
            &win.get_profile_new_name(),
            &win.get_profile_new_ssids(),
        );
        apply_profiles(&win, &model::profiles_view()); // 先刷新，再写提示（否则提示会被覆盖 ✗）
        win.set_message(SharedString::from(text.as_str()));
        win.set_message_kind(SharedString::from(kind.as_str()));
        if kind == "ok" {
            win.set_profile_new_name(SharedString::from(""));
            win.set_profile_new_ssids(SharedString::from(""));
        }
    });

    let weak = win.as_weak();
    win.on_profile_activate(move |name| {
        let Some(win) = weak.upgrade() else { return };
        let (kind, text) = model::profile_activate(name.as_str());
        // 切方案会改配置值 → 表单与列表都要跟着变 ✓
        apply_settings(&win, &model::settings_view());
        apply_profiles(&win, &model::profiles_view());
        win.set_message(SharedString::from(text.as_str()));
        win.set_message_kind(SharedString::from(kind.as_str()));
        if kind == "ok" {
            if let Some(parent) = parent_for_profile.upgrade() {
                apply(&parent, &model::collect());
            }
        }
    });

    let weak = win.as_weak();
    win.on_profile_delete(move |name| {
        let Some(win) = weak.upgrade() else { return };
        let (kind, text) = model::profile_delete(name.as_str());
        apply_profiles(&win, &model::profiles_view());
        win.set_message(SharedString::from(text.as_str()));
        win.set_message_kind(SharedString::from(kind.as_str()));
    });

    let weak = win.as_weak();
    win.on_profile_toggle_auto(move || {
        let Some(win) = weak.upgrade() else { return };
        let next = !win.get_profile_auto();
        let (kind, text) = model::profile_set_auto(next);
        apply_profiles(&win, &model::profiles_view());
        win.set_message(SharedString::from(text.as_str()));
        win.set_message_kind(SharedString::from(kind.as_str()));
    });

    let weak = win.as_weak();
    win.on_service_toggle(move || {
        let Some(win) = weak.upgrade() else { return };
        let enable = !win.get_service_installed();
        let (kind, text) = model::service_set(enable);
        apply_service(&win, &model::service_view()); // 先刷新真实状态（装没装上以系统为准 ✓）
        win.set_message(SharedString::from(text.as_str()));
        win.set_message_kind(SharedString::from(kind.as_str()));
    });

    win.on_dismiss(move || {
        // 丢掉句柄 = 关掉并释放 ✓（下次点「设置…」重建 ✓）
        let _ = holder.borrow_mut().take();
    });
}

/// 把方案页数据写进设置窗口 ✓
fn apply_profiles(win: &SettingsWindow, view: &model::ProfilesView) {
    let rows: Vec<ProfileRow> = view
        .rows
        .iter()
        .map(|row| ProfileRow {
            name: SharedString::from(row.name.as_str()),
            detail: SharedString::from(row.detail.as_str()),
            active: row.active,
        })
        .collect();
    win.set_profile_rows(ModelRc::new(VecModel::from(rows)));
    win.set_profiles_summary(SharedString::from(view.summary.as_str()));
    win.set_profile_auto(view.auto_switch);
}

/// 把「运行方式」一屏写进设置窗口 ✓
fn apply_service(win: &SettingsWindow, view: &model::ServiceView) {
    win.set_service_line(SharedString::from(view.line.as_str()));
    win.set_service_hint(SharedString::from(view.hint.as_str()));
    win.set_service_installed(view.installed);
}

/// 数据目录（路径太长就省略中间 ✓）
fn shorten_dir() -> String {
    let dir = platform::data_dir().display().to_string();
    model::shorten(&dir, 70)
}

/// 把视图模型写进界面属性。
fn apply(ui: &AppWindow, dash: &model::Dashboard) {
    ui.set_version_line(SharedString::from(dash.version_line.as_str()));
    ui.set_channel_line(SharedString::from(dash.channel_line.as_str()));
    ui.set_is_prerelease(dash.is_prerelease);
    ui.set_os_line(SharedString::from(dash.os_line.as_str()));
    ui.set_target_line(SharedString::from(dash.target_line.as_str()));
    ui.set_portable_line(SharedString::from(dash.portable_line.as_str()));
    ui.set_gateway_line(SharedString::from(dash.gateway_line.as_str()));
    ui.set_account_line(SharedString::from(dash.account_line.as_str()));
    ui.set_interval_line(SharedString::from(dash.interval_line.as_str()));
    ui.set_interval_note(SharedString::from(dash.interval_note.as_str()));
    ui.set_data_dir_line(SharedString::from(dash.data_dir_line.as_str()));
    ui.set_config_line(SharedString::from(dash.config_line.as_str()));
    ui.set_service_line(SharedString::from(dash.service_line.as_str()));
    ui.set_background_line(SharedString::from(dash.background_line.as_str()));
    // 两条统计条（2.x 状态页的「日常 5 格 / 诊断 4 格」）：
    // 内容全部来自上面那些字段 —— 界面层只是换个摆法，不加新判断 ✓（R7）
    // （上一轮把它们压成 3+3 是为了绕开一个**假**溢出 ✗：那是截屏脚本没声明 DPI 感知、
    //   只拍到窗口左上角造成的 ✗。布局本身没问题，格数与文案都还原成 2.x 的样子 ✓）
    ui.set_daily_cells(ModelRc::new(VecModel::from(vec![
        cell("运行方式", &dash.service_line, &dash.background_line),
        cell("当前账号", &dash.account_line, "已脱敏"),
        cell("自动检查", &dash.interval_line, &dash.interval_note),
        cell("认证网关", &dash.gateway_line, "校园网 Dr.COM"),
        cell("数据目录", &model::shorten(&dash.data_dir_line, 34), &dash.config_line),
    ])));
    ui.set_diag_cells(ModelRc::new(VecModel::from(vec![
        cell("平台", &dash.os_line, &dash.target_line),
        cell("便携版本", &dash.portable_line, "数据放哪由它决定"),
        cell("版本", &dash.version_line, &dash.channel_line),
        cell("配置", &dash.config_line, &model::shorten(&dash.data_dir_line, 34)),
    ])));
}

/// 统计条的一格 ✓（kind 留空 = 普通格；后面要标红某格时就给 "warn"/"ok" ✓）
fn cell(label: &str, value: &str, note: &str) -> StatCell {
    StatCell {
        label: SharedString::from(label),
        value: SharedString::from(value),
        note: SharedString::from(note),
        kind: SharedString::from(""),
    }
}

/// 更新结果区（颜色 + 文本 + 终端窗徽标一起给，省得界面自己判断 ✓）。
fn set_result(ui: &AppWindow, kind: &str, text: &str) {
    ui.set_result_kind(SharedString::from(kind));
    ui.set_result_text(SharedString::from(text));
    ui.set_result_badge(SharedString::from(badge_for(kind)));
}

/// 「更新」行（颜色 + 文本）—— 与结果窗同一套 kind 约定（ok / warn / danger / accent / info）✓
fn set_update(ui: &AppWindow, kind: &str, text: &str) {
    ui.set_update_kind(SharedString::from(kind));
    ui.set_update_line(SharedString::from(text));
}

/// 「版本回滚」区（一行说明 + 可选版本列表）—— 界面只负责画 ✓
fn apply_rollback(ui: &AppWindow, view: &model::RollbackView) {
    ui.set_rollback_available(view.available);
    ui.set_rollback_line(SharedString::from(view.line.as_str()));
    let entries: Vec<RollbackEntry> = view
        .entries
        .iter()
        .map(|entry| RollbackEntry {
            version: SharedString::from(entry.version.as_str()),
            label: SharedString::from(entry.label.as_str()),
        })
        .collect();
    ui.set_rollback_entries(ModelRc::new(VecModel::from(entries)));
}

/// 结果类型 → 终端窗右上角那枚徽标 ✓
fn badge_for(kind: &str) -> &'static str {
    match kind {
        "ok" => "成功",
        "warn" => "警告",
        "danger" => "错误",
        _ => "结果",
    }
}
