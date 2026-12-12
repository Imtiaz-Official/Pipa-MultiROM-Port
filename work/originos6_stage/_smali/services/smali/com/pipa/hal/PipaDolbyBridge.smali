.class public Lcom/pipa/hal/PipaDolbyBridge;
.super Ljava/lang/Object;
.source "PipaDolbyBridge.java"


# direct methods
.method public constructor <init>()V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method

.method public static initPermissions(Landroid/content/Context;)V
    .locals 6
    .param p0, "context"    # Landroid/content/Context;

    if-nez p0, :cond_ctx_ok

    return-void

    :cond_ctx_ok
    :try_start_all
    invoke-virtual {p0}, Landroid/content/Context;->getContentResolver()Landroid/content/ContentResolver;

    move-result-object v0

    const-string v1, "pipa_dolby_inited"

    const/4 v2, 0x0

    invoke-static {v0, v1, v2}, Landroid/provider/Settings$Global;->getInt(Landroid/content/ContentResolver;Ljava/lang/String;I)I

    move-result v3

    if-eqz v3, :cond_do_init

    return-void

    :cond_do_init
    invoke-virtual {p0}, Landroid/content/Context;->getPackageManager()Landroid/content/pm/PackageManager;

    move-result-object v2

    const-string v3, "org.lunaris.dolby"

    const/4 v4, 0x0

    invoke-virtual {v2, v3, v4}, Landroid/content/pm/PackageManager;->getPackageUid(Ljava/lang/String;I)I

    move-result v2

    const-string v4, "appops"

    invoke-virtual {p0, v4}, Landroid/content/Context;->getSystemService(Ljava/lang/String;)Ljava/lang/Object;

    move-result-object v4

    check-cast v4, Landroid/app/AppOpsManager;

    if-eqz v4, :cond_skip_appop

    const/16 v5, 0x2b

    const/4 p0, 0x0

    invoke-virtual {v4, v5, v2, v3, p0}, Landroid/app/AppOpsManager;->setMode(IILjava/lang/String;I)V

    :cond_skip_appop
    const-string v2, "user_setup_complete"

    const/4 v4, 0x0

    invoke-static {v0, v2, v4}, Landroid/provider/Settings$Secure;->getInt(Landroid/content/ContentResolver;Ljava/lang/String;I)I

    move-result v2

    if-eqz v2, :cond_wait_setup

    const-string v2, "notification"

    invoke-static {v2}, Landroid/os/ServiceManager;->getService(Ljava/lang/String;)Landroid/os/IBinder;

    move-result-object v2

    if-eqz v2, :cond_wait_setup

    invoke-static {v2}, Landroid/app/INotificationManager$Stub;->asInterface(Landroid/os/IBinder;)Landroid/app/INotificationManager;

    move-result-object v2

    if-eqz v2, :cond_wait_setup

    new-instance v4, Landroid/content/ComponentName;

    const-string v5, "org.lunaris.dolby.service.DolbyNotificationListener"

    invoke-direct {v4, v3, v5}, Landroid/content/ComponentName;-><init>(Ljava/lang/String;Ljava/lang/String;)V

    const/4 v3, 0x0

    const/4 v5, 0x1

    invoke-interface {v2, v4, v3, v5, v5}, Landroid/app/INotificationManager;->setNotificationListenerAccessGrantedForUser(Landroid/content/ComponentName;IZZ)V

    invoke-static {v0, v1, v5}, Landroid/provider/Settings$Global;->putInt(Landroid/content/ContentResolver;Ljava/lang/String;I)Z

    :cond_wait_setup
    :try_end_all
    .catch Ljava/lang/Throwable; {:try_start_all .. :try_end_all} :catch_all

    goto :goto_done

    :catch_all
    move-exception v0

    :goto_done
    return-void
.end method
