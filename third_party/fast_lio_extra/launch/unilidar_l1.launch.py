import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    pkg_share = get_package_share_directory('fast_lio')
    config_file = os.path.join(pkg_share, 'config', 'unilidar_l1.yaml')

    return LaunchDescription([
        Node(
            package='fast_lio',
            executable='fastlio_mapping',
            name='laser_mapping',
            output='screen',
            parameters=[config_file],
        )
    ])
