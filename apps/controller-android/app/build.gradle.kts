plugins {
    alias(libs.plugins.android.application)   // compiles Kotlin too (AGP 9 built-in Kotlin)
    alias(libs.plugins.kotlin.compose)
}

// apps/controller-android -> repository root. Player text and the app icon come from the
// platform, so the tablet never has its own copy of either.
val repoRoot: File = rootDir.resolve("../..").canonicalFile

/** Codex's app icon (shared art) -> mipmap launcher icon, as a generated resource folder. */
abstract class LauncherIconTask : DefaultTask() {
    @get:InputFile
    abstract val icon: RegularFileProperty

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun copy() {
        val folder = outputDir.get().asFile.resolve("mipmap-xxxhdpi")
        folder.mkdirs()
        icon.get().asFile.copyTo(folder.resolve("ic_launcher.png"), overwrite = true)
    }
}

val launcherIcon = tasks.register<LauncherIconTask>("launcherIcon") {
    icon.set(repoRoot.resolve("platform/unity/com.dropshot.art/Runtime/Resources/DropShot/UI/AppIcon.png"))
}

android {
    namespace = "com.dropshot.controller"
    compileSdk = 37   // the platform Android Studio's setup wizard installs (Android 17)

    defaultConfig {
        applicationId = "com.dropshot.controller"
        minSdk = 26
        targetSdk = 35    // runtime behaviour the app was designed and checked against
        versionCode = 1
        versionName = "0.1.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            // Sideloaded on the facility tablet. The debug key of the PC that builds it signs the
            // release, so every rebuild on this PC installs over the previous one.
            signingConfig = signingConfigs.getByName("debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }
}

androidComponents {
    onVariants { variant ->
        variant.sources.res?.addGeneratedSourceDirectory(launcherIcon, LauncherIconTask::outputDir)
        // en.json, th.json, zh.json straight from platform/i18n (Kotlin targets compileOptions' 17)
        variant.sources.assets?.addStaticSourceDirectory(repoRoot.resolve("platform/i18n").path)
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.foundation)
    implementation(libs.compose.material3)
    implementation(libs.coroutines.android)
    implementation(libs.okhttp)

    testImplementation(libs.junit)
}
