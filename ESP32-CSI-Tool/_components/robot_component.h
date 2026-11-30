#ifndef ESP32_CSI_ROBOT_COMPONENT_H
#define ESP32_CSI_ROBOT_COMPONENT_H

// EdgeSense robot hardware on the LAFVIN car: two DC motors through an L298N (IN1-IN4 for direction,
// ENA/ENB as PWM speed) and an HC-SR04 ultrasonic sensor (its 5 V Echo must reach the ESP32 through a
// resistor divider). Pins and speeds come from menuconfig (EdgeSense Robot).

#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_timer.h"
#include "rom/ets_sys.h"

#define ROBOT_PWM_MODE LEDC_LOW_SPEED_MODE
#define ROBOT_PWM_TIMER LEDC_TIMER_0
#define ROBOT_PWM_LEFT LEDC_CHANNEL_0
#define ROBOT_PWM_RIGHT LEDC_CHANNEL_1

static void robot_output(int pin) {
    gpio_reset_pin((gpio_num_t) pin);
    gpio_set_direction((gpio_num_t) pin, GPIO_MODE_OUTPUT);
    gpio_set_level((gpio_num_t) pin, 0);
}

void robot_init() {
    // Direction pins low first, so the motors cannot twitch while the rest is configured.
    robot_output(CONFIG_ROBOT_PIN_IN1);
    robot_output(CONFIG_ROBOT_PIN_IN2);
    robot_output(CONFIG_ROBOT_PIN_IN3);
    robot_output(CONFIG_ROBOT_PIN_IN4);

    ledc_timer_config_t timer = {};
    timer.speed_mode = ROBOT_PWM_MODE;
    timer.duty_resolution = LEDC_TIMER_8_BIT;  // duty 0..255, same scale as Arduino analogWrite
    timer.timer_num = ROBOT_PWM_TIMER;
    timer.freq_hz = 1000;
    timer.clk_cfg = LEDC_AUTO_CLK;
    ledc_timer_config(&timer);

    const int pins[2] = {CONFIG_ROBOT_PIN_ENA, CONFIG_ROBOT_PIN_ENB};
    const ledc_channel_t channels[2] = {ROBOT_PWM_LEFT, ROBOT_PWM_RIGHT};
    for (int i = 0; i < 2; i++) {
        ledc_channel_config_t ch = {};
        ch.gpio_num = pins[i];
        ch.speed_mode = ROBOT_PWM_MODE;
        ch.channel = channels[i];
        ch.intr_type = LEDC_INTR_DISABLE;
        ch.timer_sel = ROBOT_PWM_TIMER;
        ch.duty = 0;
        ch.hpoint = 0;
        ledc_channel_config(&ch);
    }

    gpio_reset_pin((gpio_num_t) CONFIG_ROBOT_PIN_TRIG);
    gpio_set_direction((gpio_num_t) CONFIG_ROBOT_PIN_TRIG, GPIO_MODE_OUTPUT);
    gpio_set_level((gpio_num_t) CONFIG_ROBOT_PIN_TRIG, 0);
    gpio_reset_pin((gpio_num_t) CONFIG_ROBOT_PIN_ECHO);
    gpio_set_direction((gpio_num_t) CONFIG_ROBOT_PIN_ECHO, GPIO_MODE_INPUT);
}

// Forward uses the kit's go_forward() pattern: IN1 high / IN2 low, IN3 high / IN4 low; reverse swaps them.
// duty > 0 forward, duty < 0 reverse, 0 stops (coast; all direction pins low).
void robot_drive(int duty) {
    int fwd = duty > 0, rev = duty < 0;
    uint32_t mag = (uint32_t) (duty < 0 ? -duty : duty);
    gpio_set_level((gpio_num_t) CONFIG_ROBOT_PIN_IN1, fwd);
    gpio_set_level((gpio_num_t) CONFIG_ROBOT_PIN_IN2, rev);
    gpio_set_level((gpio_num_t) CONFIG_ROBOT_PIN_IN3, fwd);
    gpio_set_level((gpio_num_t) CONFIG_ROBOT_PIN_IN4, rev);
    ledc_set_duty(ROBOT_PWM_MODE, ROBOT_PWM_LEFT, mag);
    ledc_update_duty(ROBOT_PWM_MODE, ROBOT_PWM_LEFT);
    ledc_set_duty(ROBOT_PWM_MODE, ROBOT_PWM_RIGHT, mag);
    ledc_update_duty(ROBOT_PWM_MODE, ROBOT_PWM_RIGHT);
}

// One HC-SR04 measurement in cm, or -1 if no echo (nothing within ~5 m, or sensor not connected).
float robot_distance_cm() {
    const int64_t timeout_us = 30000;
    gpio_set_level((gpio_num_t) CONFIG_ROBOT_PIN_TRIG, 1);
    ets_delay_us(10);
    gpio_set_level((gpio_num_t) CONFIG_ROBOT_PIN_TRIG, 0);

    int64_t t0 = esp_timer_get_time();
    while (gpio_get_level((gpio_num_t) CONFIG_ROBOT_PIN_ECHO) == 0) {
        if (esp_timer_get_time() - t0 > timeout_us) {
            return -1;
        }
    }
    int64_t rise = esp_timer_get_time();
    while (gpio_get_level((gpio_num_t) CONFIG_ROBOT_PIN_ECHO) == 1) {
        if (esp_timer_get_time() - rise > timeout_us) {
            return -1;
        }
    }
    return (esp_timer_get_time() - rise) / 58.0f;  // same conversion as the kit code
}

#endif //ESP32_CSI_ROBOT_COMPONENT_H
