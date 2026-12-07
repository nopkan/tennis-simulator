package com.dropshot.controller

import android.content.Intent
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import com.dropshot.controller.ui.ControllerApp
import com.dropshot.controller.ui.DropShotTheme

/**
 * Drop Shot Controller: the Android tablet is the player's controller. It finds the Drop Shot PC on
 * the Wi-Fi, pairs once with the PIN on the projector, then picks the game and the language and
 * drives the PUSUN ball machine through the PC. It shows no game visuals; the projector does.
 */
class MainActivity : ComponentActivity() {
    private val vm: ControllerViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)   // a sleeping tablet drops the link
        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowCompat.getInsetsController(window, window.decorView).apply {
            hide(WindowInsetsCompat.Type.systemBars())
            systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        }
        if (savedInstanceState == null) intent?.data?.let(vm::handleLink)
        setContent { DropShotTheme { ControllerApp(vm) } }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.data?.let(vm::handleLink)
    }

    override fun onStart() {
        super.onStart()
        vm.resume()
    }

    override fun onStop() {
        vm.pause()   // the PC STOPs the machine if it was feeding: an unseen controller can't press STOP
        super.onStop()
    }
}
