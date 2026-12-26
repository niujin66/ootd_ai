package com.ootd.ai.ui.components

import android.graphics.BitmapFactory
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.R
import com.ootd.ai.data.UserAvatarSpec
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdOnInk

/**
 * 统一用户头像展示组件（支持相册自定义头像 / 衣序小蓝兔预设 / 默认字母头像），
 * 完整响应亮色、暗夜与盲人高对比三态配色。
 */
@Composable
fun UserAvatarBadge(
    displayName: String,
    avatarSpec: UserAvatarSpec,
    size: Dp = 56.dp,
    showEditBadge: Boolean = false,
    onClick: (() -> Unit)? = null,
    modifier: Modifier = Modifier
) {
    val cs = MaterialTheme.colorScheme
    val customBitmap = remember(avatarSpec) {
        if (avatarSpec is UserAvatarSpec.CustomFile) {
            runCatching { BitmapFactory.decodeFile(avatarSpec.filePath)?.asImageBitmap() }.getOrNull()
        } else {
            null
        }
    }
    val initialChar = (displayName.trim().firstOrNull() ?: '衣').uppercase()

    Box(
        modifier = modifier
            .size(size)
            .then(
                if (onClick != null) {
                    Modifier
                        .clip(CircleShape)
                        .clickable(role = Role.Button, onClick = onClick)
                        .semantics { contentDescription = "更换个人头像" }
                } else {
                    Modifier
                }
            )
    ) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .clip(CircleShape)
                .background(OotdAccentIndigo)
                .border(1.2.dp, OotdHairlineStrong, CircleShape),
            contentAlignment = Alignment.Center
        ) {
            when {
                customBitmap != null -> Image(
                    bitmap = customBitmap,
                    contentDescription = "用户自定义头像",
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize()
                )
                avatarSpec is UserAvatarSpec.MascotPreset -> Image(
                    painter = painterResource(id = R.drawable.mascot_bunny),
                    contentDescription = "衣序小蓝兔头像",
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize()
                )
                else -> Text(
                    text = initialChar,
                    color = OotdOnInk,
                    fontWeight = FontWeight.Bold,
                    fontSize = (size.value * 0.39f).sp
                )
            }
        }

        if (showEditBadge) {
            Surface(
                shape = CircleShape,
                color = cs.surface,
                border = BorderStroke(1.dp, cs.outline),
                modifier = Modifier
                    .align(Alignment.BottomEnd)
                    .size((size * 0.36f).coerceIn(18.dp, 22.dp))
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Text(
                        text = "✎",
                        fontSize = 10.sp,
                        fontWeight = FontWeight.Bold,
                        color = cs.onSurface
                    )
                }
            }
        }
    }
}

/**
 * 更换头像弹窗（相册选图 / 衣序小蓝兔预设 / 恢复默认字母头像）。
 */
@Composable
fun AvatarPickerDialog(
    displayName: String,
    currentSpec: UserAvatarSpec,
    onPickFromGallery: () -> Unit,
    onSelectMascot: () -> Unit,
    onResetDefault: () -> Unit,
    onDismiss: () -> Unit
) {
    val cs = MaterialTheme.colorScheme
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = cs.surface,
        title = {
            Text("更换个人头像", fontWeight = FontWeight.Bold, color = cs.onSurface)
        },
        text = {
            Column(
                modifier = Modifier.fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                UserAvatarBadge(
                    displayName = displayName,
                    avatarSpec = currentSpec,
                    size = 84.dp
                )
                Text(
                    text = "头像仅加密保存在本机私有空间，不会未经同意上传。",
                    fontSize = 12.sp,
                    color = cs.onSurfaceVariant
                )
                Button(
                    onClick = onPickFromGallery,
                    colors = ButtonDefaults.buttonColors(containerColor = cs.primary, contentColor = cs.onPrimary),
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                ) {
                    Text("从相册选择照片", fontWeight = FontWeight.SemiBold)
                }
                OutlinedButton(
                    onClick = onSelectMascot,
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.dp, cs.outline),
                    modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Image(
                            painter = painterResource(id = R.drawable.mascot_bunny),
                            contentDescription = null,
                            modifier = Modifier.size(22.dp).clip(CircleShape),
                            contentScale = ContentScale.Crop
                        )
                        Text("使用衣序小蓝兔头像", color = cs.onSurface, fontWeight = FontWeight.Medium)
                    }
                }
                if (currentSpec !is UserAvatarSpec.DefaultMonogram) {
                    TextButton(
                        onClick = onResetDefault,
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text("恢复默认字母头像", color = cs.onSurfaceVariant)
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) {
                Text("关闭", color = cs.primary)
            }
        }
    )
}
